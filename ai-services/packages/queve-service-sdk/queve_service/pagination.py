"""The pages of a list that grows, by keyset, all in the same way (docs/design/custom-services.md, 4.15.1): a route of a service
and those of the portal (portal/config/apitools.py) take `limit` and `cursor`, and answer `has_more` and `next_cursor`.

    page = paginate(Note.objects.filter(project_id=p), request.GET, descending=True)
    return ok(page.body([as_json(n) for n in page.items]))
"""

from __future__ import annotations

import base64
from dataclasses import dataclass

from queve_common.texts import texts_of

from .errors import QueveError

t = texts_of(__file__)


@dataclass
class Page:
    items: list
    has_more: bool
    next_cursor: str | None

    def body(self, data: list, name: str = "data") -> dict:
        """The answer of a list: its rows under `name` (data, as the projects; names and tokens keep theirs), whether
        there are more and the cursor of the next page."""
        return {**({"object": "list"} if name == "data" else {}), name: data, "has_more": self.has_more,
                "next_cursor": self.next_cursor}


def _encode(value) -> str:
    return base64.urlsafe_b64encode(str(value).encode()).decode().rstrip("=")


def _decode(cursor: str) -> str:
    try:
        return base64.urlsafe_b64decode(cursor + "=" * (-len(cursor) % 4)).decode()
    except (ValueError, UnicodeDecodeError):
        raise QueveError(400, t("The cursor is not valid."), "invalid_cursor") from None


def paginate(qs, query, *, default: int = 50, maximum: int = 500, key: str = "pk", descending: bool = False) -> Page:
    """A page of a queryset by keyset (docs/design/custom-services.md, 4.15.1): ordered by `key`, which is unique (the
    primary key, or the e-mail of the members of a project), ascending or, with `descending`, the latest first;
    `limit` (from 1 to `maximum`, `default` if it is missing) and `cursor` (opaque: the key of the last row, in base 64)
    come from the query of the request. Asks the database for one row more than the page, to know whether there are
    more, and never counts."""
    try:
        limit = min(max(int(query.get("limit", default)), 1), maximum)
    except ValueError:
        raise QueveError(400, t("«limit» is a number from 1 to {0}.", maximum), "invalid_parameter") from None
    qs = qs.order_by(f"-{key}" if descending else key)
    cursor = query.get("cursor")
    if cursor:
        value = _decode(cursor)
        if key in ("pk", "id"):
            if not value.isdecimal():
                raise QueveError(400, t("The cursor is not valid."), "invalid_cursor")
            value = int(value)
        qs = qs.filter(**{f"{key}__{'lt' if descending else 'gt'}": value})
    rows = list(qs[:limit + 1])
    items = rows[:limit]
    more = len(rows) > limit
    return Page(items, more, _encode(getattr(items[-1], key)) if more else None)
