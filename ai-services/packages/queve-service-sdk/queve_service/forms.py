"""The forms of Django in a route of a service of the SDK: the forms stay the validators of what a person writes, and an
interface paints what they describe (the pages of the shell ask ?describe=true).

    form_schema(form) -> list[dict]     each field: its type, label, help, whether it is required, its value, its choices…
    errors_json(form) -> dict           the errors of a form, by field (the `fields` of a 400 invalid_fields)
    form_text(value) -> str             a value of the JSON as a form receives it (null: empty; true: "on")

The portal takes these from here too (portal/config/apitools.py).
"""

from __future__ import annotations

from datetime import date, time
from decimal import Decimal


def _field_type(field) -> str:
    from django import forms

    widget = field.widget
    if isinstance(widget, forms.CheckboxInput):
        return "checkbox"
    if isinstance(widget, forms.Textarea):
        return "textarea"
    if isinstance(field, forms.FileField):
        return "file"
    if isinstance(widget, forms.RadioSelect):
        return "radio"
    if isinstance(widget, forms.Select):
        return "select"
    kind = widget.attrs.get("type") or getattr(widget, "input_type", "text")
    return {"datetime-local": "datetime", "date": "date", "url": "url", "number": "number",
            "password": "password"}.get(kind, "text")


def _field_value(value):
    from datetime import datetime

    if isinstance(value, datetime):
        return value.strftime("%Y-%m-%dT%H:%M")
    if isinstance(value, date):
        return value.isoformat()
    if value is None:
        return ""
    return value


# What a field may say besides, from the attributes of its widget, so that an interface paints it as the page did.
FIELD_ATTRS = ("rows", "min", "max", "accept")


def form_schema(form) -> list[dict]:
    """The description of a form of Django, to paint it (the forms stay the validators; an interface paints what they
    say): each field with its type, label, help, whether it is required, its value, its choices, its maximum length
    and, if its widget has them, its rows, its minimum and maximum and the files it accepts (`attrs`)."""
    out = []
    for name, field in form.fields.items():
        kind = _field_type(field)
        value = form[name].value()
        if kind == "checkbox":
            value = bool(value)
        elif kind == "password":       # a key is never given back (the form keeps the one it had when empty)
            value = ""
        elif kind == "datetime" and isinstance(value, str) and " " in value:
            value = value.replace(" ", "T")[:16]
        attrs = {k: int(v) if isinstance(v, str) and v.isdigit() else v
                 for k, v in field.widget.attrs.items() if k in FIELD_ATTRS}
        out.append({
            "name": name, "type": kind, "label": str(field.label or name), "help": str(field.help_text or ""),
            "required": field.required, "disabled": field.disabled, "value": _field_value(value),
            "choices": [[str(v), str(label)] for v, label in field.choices] if hasattr(field, "choices") else None,
            "maxLength": getattr(field, "max_length", None), **({"attrs": attrs} if attrs else {}),
        })
    return out


def errors_json(form) -> dict:
    """The errors of a form, by field, as the API of the experts gives them."""
    return {name: [e["message"] for e in errors] for name, errors in form.errors.get_json_data().items()}


def form_text(value) -> str:
    """A value of the JSON as a form receives it: null is empty."""
    if value is None:
        return ""
    if isinstance(value, bool):
        return "on" if value else ""
    if isinstance(value, (date, time, Decimal, int, float)):
        return str(value)
    return value
