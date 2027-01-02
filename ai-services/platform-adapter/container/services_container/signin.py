"""The sign-in of the people with Keycloak: OpenID Connect, by the library that the portal uses (mozilla-django-oidc), which makes
and checks the state, the nonce and the PKCE, asks the tokens with the secret of the client and only goes back to an address of
this site. What it does not check of the token of identity, its issuer and for whom it is, is here."""

from __future__ import annotations

import logging
from contextlib import contextmanager
from urllib.parse import urlencode

import jwt
import requests
from django.conf import settings
from django.contrib.auth import logout
from django.contrib.auth.hashers import make_password
from django.core.exceptions import SuspiciousOperation
from mozilla_django_oidc.auth import OIDCAuthenticationBackend
from mozilla_django_oidc.views import OIDCAuthenticationCallbackView
from queve_service.errors import QueveError

import sources

from . import platform, tokens

log = logging.getLogger("queve.services")


class Keycloak(OIDCAuthenticationBackend):
    def _verify_jws(self, payload, key):
        return jwt.decode(payload, key, algorithms=[self.OIDC_RP_SIGN_ALGO], audience=self.OIDC_RP_CLIENT_ID, issuer=settings.OIDC_ISSUER,
                          leeway=30, options={"require": ["exp", "iat", "iss", "aud", "sub", "nonce"]})

    def get_token(self, payload):
        self.request.tokens_given = super().get_token(payload)
        return self.request.tokens_given

    def get_userinfo(self, access_token, id_token, payload):
        return payload              # the token of identity, already verified, says it all

    def verify_claims(self, claims):
        return sources.SUBJECT.fullmatch(claims["sub"]) is not None

    def filter_users_by_claims(self, claims):
        return self.UserModel.objects.filter(username=claims["sub"])

    def create_user(self, claims):
        # Only once: another password would end the sessions of the person in other browsers. Two tabs can enter at the same time the
        # first time: the one that comes later finds the person that the other one has made.
        user, _ = self.UserModel.objects.get_or_create(username=claims["sub"], defaults={"password": make_password(None)})
        return self.update_user(user, claims)

    def update_user(self, user, claims):
        user.first_name, user.last_name = claims.get("given_name", "")[:150], claims.get("family_name", "")[:150]
        user.email = claims.get("email", "")[:254]
        user.save()
        return user


class Callback(OIDCAuthenticationCallbackView):
    """The return from Keycloak. What is wrong takes the person to the first page, which says that they have not signed in."""

    def login_success(self):
        sign_ins = platform.who_pays().sign_ins
        sign_ins.end(self.request.session)              # that of before in this browser, maybe of somebody else
        response = super().login_success()
        subject = self.user.get_username()              # ty: ignore[missing-union-attribute] - here the person has signed in
        sign_ins.start(self.request.session, subject, self.request.tokens_given)      # ty: ignore[missing-attribute] - of get_token
        return response

    def get(self, request):
        try:
            return super().get(request)
        except (SuspiciousOperation, jwt.InvalidTokenError, requests.RequestException) as e:
            log.warning("a sign-in failed: %s", type(e).__name__)
            return self.login_failure()


def logout_url(request) -> str:
    """To leave Keycloak too, and come back."""
    return f"{settings.OIDC_OP_LOGOUT_ENDPOINT}?" + urlencode({
        "client_id": settings.OIDC_RP_CLIENT_ID, "post_logout_redirect_uri": f"{settings.SERVICES_URL}/",
        "id_token_hint": request.session.get("oidc_id_token", "")})


def person(request):
    """Who has signed in, or 401. It is looked at each time that the frame asks something: once their sign-in is over, or their
    account is disabled, the session ends."""
    if not request.user.is_authenticated:
        raise tokens.signed_out()
    with ending(request):
        platform.who_pays().check(request.session, request.user.username)
    return request.user


@contextmanager
def ending(request):
    """The session ends if what is asked says that the person is no longer signed in."""
    try:
        yield
    except QueveError as e:
        if e.code == "signed_out":
            logout(request)
        raise
