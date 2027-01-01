"""The sealed columns of a service with the SDK (docs/design/software-architecture.md, 2.15): encrypted and decrypted in
the process with the keys of the data of its connection (datakeys.py), never by a call to queve for each value. The
same format as the columns of the Governance (portal/datakeys/fields.py), which are these with the keys of its own database,
so a value sealed in one opens in the other.

    notes = SealedTextField(owner="data_owner")
    messages = SealedJSONField(owner="data_owner", default=list)

    rows = prefetch_keys(Note.objects.filter(project_id=p), "notes")   the keys of a page of rows, in one call

`owner` names a method of the model that gives (project identifier, subject of the person or "") of the row, or None
(a row that is not of a project: kept as it is). The connection is that of the app of the model
(web.connection(<app_label>)).

- **Empty stays empty,** so that «has none» is still asked in the database.
- **Without a key, an error** (Unavailable): what has to be sealed is never kept in the clear.
- **What cannot be read is treated as empty** (its key was destroyed: its project or its person were deleted).
- **A value written before it was sealed is read as it is.**
- **QuerySet.update() does not seal** (it does not go through pre_save): give it `seal(row, "field", value)`.
- **A page of rows,** prefetch_keys first: one call for the keys of every row, instead of one for each value that the
  process does not have yet. It reads the values as they are in the database (without decrypting them, and without a
  Cast), so it works the same with SQLite and PostgreSQL.

It cannot be looked up nor sorted by its value in the database.
"""

from __future__ import annotations

import json

from django.db import models

from .datakeys import is_sealed


def _keys(model):
    from .web import connection

    return connection(model._meta.app_label).keys


class SealedField:
    """What the sealed columns share: their owner, and the encryption when the row is saved. Where the keys come from is
    in seal_text and unseal_text."""

    def __init__(self, *args, owner: str = "data_owner", **kwargs):
        self.owner = owner
        super().__init__(*args, **kwargs)

    def deconstruct(self):
        name, path, args, kwargs = super().deconstruct()
        if self.owner != "data_owner":
            kwargs["owner"] = self.owner
        return name, path, args, kwargs

    def owner_of(self, instance) -> tuple[str, str] | None:
        return getattr(instance, self.owner)()

    def pre_save(self, instance, add):
        return self.seal_for(instance, super().pre_save(instance, add))

    def seal_text(self, instance, text: str) -> str:
        """The text encrypted with the key of the owner of the row."""
        return _keys(self.model).seal(text, self.owner_of(instance))

    def unseal_text(self, value: str) -> str | None:
        """The text of an encrypted value, or None if it cannot be read."""
        return _keys(self.model).unseal(value)


class SealedTextField(SealedField, models.TextField):
    """A text (max_length is only that of its forms: the column is text, as long as its encryption)."""

    def seal_for(self, instance, value):
        if not value or is_sealed(value):
            return value
        return self.seal_text(instance, value)

    def from_db_value(self, value, expression, connection):
        if not is_sealed(value):
            return value
        found = self.unseal_text(value)
        return "" if found is None else found


class SealedJSONField(SealedField, models.JSONField):
    """A JSON value, kept as a JSON string with its encryption."""

    def seal_for(self, instance, value):
        if not value or is_sealed(value):
            return value
        return self.seal_text(instance, json.dumps(value, cls=self.encoder))

    def from_db_value(self, value, expression, connection):
        value = super().from_db_value(value, expression, connection)
        if not is_sealed(value):
            return value
        found = self.unseal_text(value)
        return self.get_default() if found is None else json.loads(found, cls=self.decoder)


def seal(instance, name: str, value):
    """A value of a sealed field of a row encrypted as it is saved, for QuerySet.update()."""
    return instance._meta.get_field(name).seal_for(instance, value)


def _raw(value):
    """A value of a sealed column as the database gives it: the text, or the JSON string of a JSON column."""
    if isinstance(value, bytes):
        value = value.decode()
    if isinstance(value, str) and value.startswith('"'):
        try:
            value = json.loads(value)
        except ValueError:
            pass
    return value


def prefetch_keys(queryset, *names: str):
    """The keys of the sealed columns `names` (all of the model by default) of the rows of `queryset`, in one call to
    queve; the queryset, to go on with it. It reads the values as text, without the converters of the fields (each
    column as an expression of a TextField, which has none: no Cast, so the same in SQLite and PostgreSQL, and only
    the public API of Django), so nothing is decrypted, nor asked, one by one."""
    from django.db.models import ExpressionWrapper, F, TextField

    model = queryset.model
    names = names or tuple(f.name for f in model._meta.concrete_fields if isinstance(f, SealedField))
    if not names:
        return queryset
    raw = {f"_sealed_{n}": ExpressionWrapper(F(n), output_field=TextField()) for n in names}
    found = [_raw(v) for row in queryset.annotate(**raw).values_list(*raw) for v in row]
    _keys(model).prefetch(v for v in found if is_sealed(v))
    return queryset
