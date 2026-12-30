"""One format for every error the API returns: Problem Details (RFC 9457)."""

from collections.abc import Mapping
from http import HTTPStatus
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from sqlalchemy.exc import TimeoutError as NoConnectionError
from sqlalchemy.orm.exc import StaleDataError
from starlette.exceptions import HTTPException


class ShopError(Exception):
    """A rule of the shop was broken. Modules raise subclasses with a clear message."""

    status = HTTPStatus.BAD_REQUEST
    headers: Mapping[str, str] = {}


class ForbiddenError(ShopError):
    status = HTTPStatus.FORBIDDEN


class NotFoundError(ShopError):
    status = HTTPStatus.NOT_FOUND


class ConflictError(ShopError):
    status = HTTPStatus.CONFLICT


class PreconditionFailedError(ShopError):
    status = HTTPStatus.PRECONDITION_FAILED


class PreconditionRequiredError(ShopError):
    status = HTTPStatus.PRECONDITION_REQUIRED


class BusyError(ShopError):
    status = HTTPStatus.SERVICE_UNAVAILABLE
    headers: Mapping[str, str] = {"Retry-After": "5"}


class InvalidField(BaseModel):
    location: list[str | int]
    message: str


class Problem(BaseModel):
    """The body of an error response."""

    title: str
    status: int
    detail: str
    errors: list[InvalidField] = []


class ProblemResponse(JSONResponse):
    media_type = "application/problem+json"


def problem_response(
    status: int,
    detail: str,
    errors: list[InvalidField] | None = None,
    headers: dict[str, str] | None = None,
) -> ProblemResponse:
    problem = Problem(
        title=HTTPStatus(status).phrase,
        status=status,
        detail=detail,
        errors=errors or [],
    )
    # `errors` only appears when there is something in it.
    content = problem.model_dump(exclude_defaults=True)
    return ProblemResponse(content, status_code=status, headers=headers)


def handle_shop_error(request: Request, error: ShopError) -> ProblemResponse:
    return problem_response(error.status, str(error), headers=dict(error.headers))


def handle_http_exception(request: Request, error: HTTPException) -> ProblemResponse:
    # Keep the headers: a 405 must name the allowed methods, for example.
    headers = dict(error.headers) if error.headers else None
    return problem_response(error.status_code, error.detail, headers=headers)


def handle_invalid_request(
    request: Request, error: RequestValidationError
) -> ProblemResponse:
    # The rejected input is left out on purpose, because it may contain a password.
    errors = [
        InvalidField(location=list(e["loc"]), message=e["msg"]) for e in error.errors()
    ]
    return problem_response(422, "The request is not valid.", errors)


def handle_no_connection(request: Request, error: NoConnectionError) -> ProblemResponse:
    """All database connections are in use, and none became free in time."""
    return problem_response(
        503, "The shop is very busy. Please try again.", headers={"Retry-After": "5"}
    )


def handle_simultaneous_change(
    request: Request, error: StaleDataError
) -> ProblemResponse:
    """Somebody changed a row between our reading and our writing it."""
    return problem_response(409, "Somebody else changed this at the same moment.")


# Replaces the 422 that FastAPI documents by default, which has another format.
PROBLEM_RESPONSES: dict[int | str, dict[str, Any]] = {
    422: {"model": Problem, "description": "The request is not valid"}
}


def add_error_handlers(app: FastAPI) -> None:
    # The decorator is called directly, because the types of `add_exception_handler`
    # do not accept a handler written for one specific exception class.
    app.exception_handler(ShopError)(handle_shop_error)
    app.exception_handler(HTTPException)(handle_http_exception)
    app.exception_handler(RequestValidationError)(handle_invalid_request)
    app.exception_handler(NoConnectionError)(handle_no_connection)
    app.exception_handler(StaleDataError)(handle_simultaneous_change)
