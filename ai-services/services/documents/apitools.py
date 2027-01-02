"""The pieces of the REST API of the documents (api/, api_jobs.py): the answers and the errors of the SDK
(queve_service.http and errors: ok, ApiError with the shape of the errors of OpenAI and a stable code), the forms
(queve_service.forms) and the pages of the lists that grow (queve_service.pagination), and here SchemaError and check_keys for
a body that does not have the shape of the API, and require_feature."""

from __future__ import annotations

from queve_service import features
from queve_service.errors import QueveError as ApiError
from queve_service.forms import errors_json, form_schema, form_text
from queve_service.http import json_body, ok
from queve_service.pagination import Page, paginate

from .texts import t

__all__ = ["ApiError", "Page", "SchemaError", "check_keys", "errors_json", "form_schema", "form_text", "json_body", "ok",
           "paginate", "require_feature"]


class SchemaError(ValueError):
    """A body that does not have the shape of the API (not a value that a form rejects)."""


def check_keys(body: dict, allowed: tuple[str, ...], where: str = "") -> None:
    unknown = [k for k in body if k not in allowed]
    if unknown:
        names = ", ".join(unknown)
        raise SchemaError(t("Unknown fields in {0}: {1}.", where, names) if where else t("Unknown fields: {0}.", names))


def require_feature(name: str) -> None:
    """A route of a function that is off answers 404."""
    if not features.enabled(name):
        raise ApiError(404, t("This function is not available in this service."), "feature_disabled")


def feature_required(*names: str):
    """Pages of a function: 404 when it (or any of the given ones) is off."""
    from functools import wraps

    def decorator(view):
        @wraps(view)
        def wrapper(request, *args, **kwargs):
            from django.http import Http404

            if not all(features.enabled(name) for name in names):
                raise Http404("feature off")
            return view(request, *args, **kwargs)
        return wrapper
    return decorator


def api_feature_required(*names: str):
    """Routes of an API of a function: 404 with an error in the format of OpenAI when it is off."""
    from functools import wraps

    def decorator(view):
        @wraps(view)
        def wrapper(request, *args, **kwargs):
            if not all(features.enabled(name) for name in names):
                return ApiError(404, t("This function is not available in this service."), "feature_disabled",
                                type="not_found").response()
            return view(request, *args, **kwargs)
        return wrapper
    return decorator
