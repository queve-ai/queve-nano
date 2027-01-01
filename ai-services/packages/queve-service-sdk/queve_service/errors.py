"""The errors of the SDK: one hierarchy, with the shape of the errors of the APIs of queve (`error.message`,
`error.type`, `error.code`), the same in a route, in a call back and in what queve answers.

    QueveError(status, message, code)     what the service answers (a route, a hook, the creation of a job)
    ├── Refused                           what queve refused (the context, the public API, the models): as it said it
    └── Unavailable                       queve does not answer now (503)

A route of the service (web.route) and the receiver of the calls back turn any of them into its answer, without more.
The portal takes the same class as its ApiError (portal/config/apitools.py), so both raise the same thing.
"""

from __future__ import annotations

from queve_common.texts import texts_of

t = texts_of(__file__)


def later(text: str) -> str:
    """A text that is said after the module is loaded, with t()."""
    return text



class QueveError(Exception):
    """An error of the API: its status, its message for the person, its stable code, its type (that of OpenAI), the
    headers to give back (Retry-After, WWW-Authenticate) and, in `extra`, what else the error says (the fields of a
    form)."""

    def __init__(self, status: int, message: str = "", code: str = "", *, type: str = "invalid_request_error",
                 headers: dict | None = None, **extra):
        super().__init__(message or code or str(status))         # str(e): its message, as the ApiError of before
        self.status, self.message, self.code, self.type = int(status), message, code, type
        self.headers, self.extra = dict(headers or {}), extra

    @classmethod
    def from_error(cls, status: int, error: dict, headers: dict | None = None):
        """From the `error` of an answer of queve ({message, type, code, …})."""
        error = dict(error or {})
        message, code = str(error.pop("message", "") or ""), str(error.pop("code", "") or "")
        kind = str(error.pop("type", "") or "invalid_request_error")
        if error.get("param") is None:
            error.pop("param", None)
        return cls(status, message, code, type=kind, headers=headers, **error)

    @property
    def error(self) -> dict:
        return {"message": self.message, "type": self.type, "code": self.code, **self.extra}

    def as_json(self) -> dict:
        return {"error": self.error}

    def response(self):
        """The answer of Django (a route of the service)."""
        from django.http import JsonResponse

        response = JsonResponse({"error": {"param": None, **self.error}}, status=self.status,
                                json_dumps_params={"ensure_ascii": False})
        for name, value in self.headers.items():
            response[name] = value
        return response


class Refused(QueveError):
    """What queve refused (a token that does not count, a permission that is missing, the quota): give it back as it
    came."""


class Unavailable(QueveError):
    """queve does not answer now: the service answers 503, and the person tries again."""

    def __init__(self, message: str = later("queve does not answer now: try in a moment."), code: str = "unavailable",
                 **kwargs):
        kwargs.setdefault("type", "service_unavailable")
        super().__init__(503, t(message), code, **kwargs)
