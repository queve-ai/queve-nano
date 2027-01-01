"""The forms of Django, for the app (docs/design/documents.md, 3.6): the forms of today stay the
validators, and the app paints what they say. `schema` describes the fields of a form (its type,
label, help, choices, value), so that what the server decides (as which visibilities a personal
assistant may have) reaches the app; `errors` is what the form found wrong."""

from __future__ import annotations

import json

from django import forms
from django.http import JsonResponse

from .apitools import form_schema
from .texts import t


def schema(form: forms.Form) -> list[dict]:
    """The fields of a form (config/apitools.form_schema, which the other services use too)."""
    return form_schema(form)


def errors(form: forms.Form, status: int = 400) -> JsonResponse:
    data = form.errors.get_json_data()
    first = next((e["message"] for errs in data.values() for e in errs), t("Check the form."))
    return JsonResponse({"error": first, "errors": data}, status=status)


def body(request) -> dict:
    """The JSON of a request, or {} (a form with nothing is invalid where it must be)."""
    try:
        data = json.loads(request.body or b"{}")
    except ValueError:
        return {}
    return data if isinstance(data, dict) else {}


def validating(request) -> bool:
    """?validate=1: the form says what is wrong without saving anything (the notices while typing)."""
    return request.GET.get("validate") == "1"


def checked(form: forms.Form) -> JsonResponse:
    """What the form finds wrong, without saving: 200, with the errors (empty if it is fine)."""
    valid = form.is_valid()
    return JsonResponse({"valid": valid, "errors": {} if valid else form.errors.get_json_data()})
