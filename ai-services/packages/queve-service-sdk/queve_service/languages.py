"""The language of each request, for the texts of the services (queve_common.texts): the one that the person chose (the cookie, which
`?lang=` of an address also puts), or else the first one that their browser asks for and there is."""

from __future__ import annotations

from queve_common.texts import LANGUAGES, speaking

COOKIE = "queve_language"
YEAR = 365 * 24 * 3600


def of(request) -> str:
    asked = [item.split(";")[0].strip()[:2].lower() for item in request.headers.get("Accept-Language", "").split(",")]
    found = [request.GET.get("lang", ""), request.COOKIES.get(COOKIE, ""), *asked]
    return next((name for name in found if name in LANGUAGES), "")


def middleware(get_response):
    def answer(request):
        with speaking(of(request)):
            response = get_response(request)
            if request.GET.get("lang") in LANGUAGES:
                response.set_cookie(COOKIE, request.GET["lang"], YEAR, secure=request.is_secure(), samesite="Lax")
            return response

    return answer
