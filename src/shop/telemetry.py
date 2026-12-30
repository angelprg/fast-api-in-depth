"""Sends measurements to a monitoring system, if there is one.

The names follow OpenTelemetry, a standard that many of these systems understand.
FastAPI measures its requests without our help as soon as `start_telemetry` was called.
"""

from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from typing import Any
from uuid import uuid4

from opentelemetry import context, metrics, trace
from opentelemetry.exporter.otlp.proto.http.metric_exporter import OTLPMetricExporter
from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
from opentelemetry.instrumentation.sqlalchemy import SQLAlchemyInstrumentor
from opentelemetry.propagate import extract, inject
from opentelemetry.sdk.metrics import MeterProvider
from opentelemetry.sdk.metrics.export import PeriodicExportingMetricReader
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor
from opentelemetry.sdk.trace.sampling import ParentBased, TraceIdRatioBased
from sqlalchemy.ext.asyncio import AsyncEngine
from taskiq import TaskiqMessage, TaskiqMiddleware, TaskiqResult

from shop.config import Settings
from shop.logs import current_context, log_context, set_context

# Works at once, but whatever it measures is thrown away until a provider is set.
meter = metrics.get_meter("shop")
tracer = trace.get_tracer("shop")


def start_telemetry(settings: Settings, process: str) -> None:
    """Call this once per process. The last numbers are sent when it ends."""
    if settings.otlp_url is None:
        return
    resource = Resource.create(
        {
            "service.name": process,
            # Two API processes must not overwrite the numbers of each other.
            "service.instance.id": str(uuid4()),
        }
    )
    url = str(settings.otlp_url).rstrip("/")
    # Adds up the numbers in memory, and sends the sums in a thread of its own. So a
    # slow monitoring system never delays a request.
    reader = PeriodicExportingMetricReader(
        OTLPMetricExporter(f"{url}/v1/metrics"),
        export_interval_millis=settings.metrics_interval.total_seconds() * 1000,
    )
    metrics.set_meter_provider(MeterProvider([reader], resource))

    traces = TracerProvider(
        # Whoever starts a trace decides for all processes whether it is recorded.
        # Otherwise, some would have holes.
        sampler=ParentBased(TraceIdRatioBased(settings.trace_ratio)),
        resource=resource,
    )
    traces.add_span_processor(BatchSpanProcessor(OTLPSpanExporter(f"{url}/v1/traces")))
    trace.set_tracer_provider(traces)


def trace_queries(*engines: AsyncEngine) -> None:
    """Make each query a part of the request or job that needs it.

    Name all engines at once. A second call would have no effect.
    """
    SQLAlchemyInstrumentor().instrument(engines=[each.sync_engine for each in engines])


def context_to_carry() -> dict[str, str]:
    """What another process needs to know, to continue what this one is doing."""
    carrier = dict(current_context())
    # Adds `traceparent`, which contains the id of the trace and of the current step.
    inject(carrier)
    return carrier


@contextmanager
def continuing(carrier: Mapping[str, str], step: str) -> Iterator[None]:
    """Do something that has started in another process."""
    for_log = {name: carrier[name] for name in {"request_id"} & carrier.keys()}
    with (
        log_context(for_log),
        tracer.start_as_current_span(step, context=extract(carrier)),
    ):
        yield


class JobContext(TaskiqMiddleware):
    """Connects each job with the request that it comes from, in logs and traces."""

    def __init__(self, tracer: trace.Tracer = tracer) -> None:
        super().__init__()
        self.tracer = tracer

    def pre_send(self, message: TaskiqMessage) -> TaskiqMessage:
        # A repeated job comes from the scheduler. It knows nothing about the request,
        # but the job still has its labels.
        message.labels = {**context_to_carry(), **message.labels}
        return message

    def pre_execute(self, message: TaskiqMessage) -> TaskiqMessage:
        # Each job runs in a task of its own, as each request does. So nothing that is
        # set here has to be reset.
        log = {"job": message.task_name, "job_id": message.task_id}
        if request_id := message.labels.get("request_id"):
            log["request_id"] = request_id
        set_context(log)
        span = self.tracer.start_span(
            f"job {message.task_name}",
            context=extract(message.labels),
            kind=trace.SpanKind.CONSUMER,
            attributes={"job.attempt": int(message.labels.get("attempt", 1))},
        )
        context.attach(trace.set_span_in_context(span))
        return message

    def post_execute(self, message: TaskiqMessage, result: TaskiqResult[Any]) -> None:
        span = trace.get_current_span()
        if result.error:
            span.record_exception(result.error)
            span.set_status(trace.StatusCode.ERROR)
        span.end()


class JobMetrics(TaskiqMiddleware):
    """Measures each job, as FastAPI does with each request."""

    def __init__(self, meter: metrics.Meter = meter) -> None:
        super().__init__()
        self.duration = meter.create_histogram(
            "shop.job.duration",
            unit="s",
            description="How long a job took, successful or not",
            # From 5 ms to the time limit. The default is made for milliseconds.
            explicit_bucket_boundaries_advisory=[
                *(0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1, 2.5, 5, 10, 30, 60)
            ],
        )

    def post_execute(self, message: TaskiqMessage, result: TaskiqResult[Any]) -> None:
        self.duration.record(
            result.execution_time,
            {
                # Not just "job". Prometheus uses that for the name of the process, and
                # would throw ours away without a word.
                "job.name": message.task_name,
                "outcome": "failed" if result.is_err else "done",
            },
        )
