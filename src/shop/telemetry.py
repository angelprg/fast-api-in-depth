"""Sends measurements to a monitoring system, if there is one.

The names follow OpenTelemetry, a standard that many of these systems understand.
FastAPI measures its requests without our help as soon as `start_telemetry` was called.
"""

from typing import Any
from uuid import uuid4

from opentelemetry import metrics
from opentelemetry.exporter.otlp.proto.http.metric_exporter import OTLPMetricExporter
from opentelemetry.sdk.metrics import MeterProvider
from opentelemetry.sdk.metrics.export import PeriodicExportingMetricReader
from opentelemetry.sdk.resources import Resource
from taskiq import TaskiqMessage, TaskiqMiddleware, TaskiqResult

from shop.config import Settings

# Works at once, but whatever it measures is thrown away until a provider is set.
meter = metrics.get_meter("shop")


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
