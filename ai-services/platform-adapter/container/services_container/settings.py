"""The settings of Django of the container of the services: those of the services deployed apart (queve_service.deployed.common)
and the sign-in of the people, all from the environment. Those of the adapter (ADAPTER_…) are in adapter.py. What it adds:

    SERVICES_URL         the address that people open: https, or http only on this machine
    SERVICES_TITLE       the name of the place in its pages («AI services» by default, in the language of QUEVE_LANGUAGE)
    SERVICES_PLATFORM_URL  the projects of the platform where the services are, for a link in the header
    SERVICES_PLATFORM_PROJECT_URL  the page of a project there, with {project} where its identifier goes
    SERVICES_KEYS_URL    where a person makes their key of a project (the page of projects of queve-nano), to link it
    SERVICES_FILES       the folder of the static files: the frame, its style and the pages of the services
    SERVICES_PERIOD      every how many seconds the projects are compared and the periodic tasks run (events.py): 300
    SERVICES_INTERNAL_URL         where the executors of the jobs reach this process, by the network of Docker (jobs/work.py, with the rest
                                  of the settings of the jobs)
    SERVICES_VOICES…              those of images, voice, video and music (offers.py)
    ADAPTER_APPLICATIONS_URL      the API of queve-nano for the applications that it has registered: with it, the container asks it
                                  for the projects and the keys of the people; without it, they paste their keys (payers.py)
    SERVICES_INSIDE_URL  where the application of a service (LibreChat) asks this container by HTTPS (federated.py)
    CONNECTOR_DOMAINS    the domains of the MCP servers that the projects may add, separated by commas: none by default
    ADAPTER_KEYCLOAK_PUBLIC_URL   the address of Keycloak for the browsers, that of its tokens (ADAPTER_KEYCLOAK_URL by default)
"""

import hashlib
import hmac
import os
from urllib.parse import urlsplit

from django.utils.functional import lazy

import adapter

from . import offers, texts

# What the conf.py of a service (queve_service.settings.of_conf) takes of the platform. A use without a model, empty: never the one of
# the double of the tests.
os.environ["QUEVE_MODELS"] = ",".join(f"{use}={model}" for use, model in (dict.fromkeys(("embedding", "rerank"), "") | adapter.models_of(os.environ)).items())
# The vLLM of a queve-nano cuts by itself an audio of more than 30 s, wherever it is, and loses the words there. The pieces, cut in the
# silences, are of 30 s at most (queve_common.executors.audio.cut_points: 1.25 times this).
os.environ.setdefault("MEDIA_TRANSCRIPTION_PART_SECONDS", "24")
# The model of voice of a queve-nano runs on, or leaves words out, in what is long: it is asked in short pieces.
if os.environ.get("ADAPTER_SOURCE", "fixed") == "nano":
    os.environ.setdefault("JOBS_SPEECH_PART_CHARACTERS", str(offers.VOICE_AT_ONCE))
os.environ.setdefault("SERVICE_DISPLAY_NAME", os.environ.get("SERVICES_TITLE") or texts.TITLE)

from queve_service.deployed.common import *  # noqa: F403
from queve_service.deployed.common import INSTALLED_APPS, MIDDLEWARE, needed

SERVICES_URL = needed("SERVICES_URL").rstrip("/")
_address = urlsplit(SERVICES_URL)
if _address.path or not (_address.scheme == "https" or _address.scheme == "http" and _address.hostname in ("127.0.0.1", "localhost")):
    raise RuntimeError("SERVICES_URL: https://<a name of its own>, without a path; http, only for 127.0.0.1 or localhost")
SERVICES_TITLE = os.environ.get("SERVICES_TITLE") or texts.TITLE
SERVICES_KEYS_URL = os.environ.get("SERVICES_KEYS_URL", "")
SERVICES_PLATFORM_URL = os.environ.get("SERVICES_PLATFORM_URL", "")
SERVICES_PLATFORM_PROJECT_URL = os.environ.get("SERVICES_PLATFORM_PROJECT_URL", "")
SERVICES_FILES = needed("SERVICES_FILES")
SERVICES_PERIOD = int(os.environ.get("SERVICES_PERIOD") or 300)
# What a service reads of the platform that serves it (getattr): its address, its name and where the builds of its pages are.
# Its name is said in the language of each one.
PUBLIC_URL, SERVICE_DISPLAY_NAME, STANDALONE_STATIC = SERVICES_URL, os.environ.get("SERVICES_TITLE") or lazy(texts.title, str)(), f"{SERVICES_FILES}/static"
APPLICATIONS_INSIDE = (os.environ.get("SERVICES_INSIDE_URL") or SERVICES_URL).rstrip("/")
CONNECTOR_DOMAINS = [name for name in (given.strip().lower().lstrip(".") for given in os.environ.get("CONNECTOR_DOMAINS", "").split(",")) if name]

# With another secret, or with another password of the only person (source fixed), nobody is signed in any more.
SECRET_KEY = hmac.new(needed("ADAPTER_SECRET").encode(), b"services-container:" + os.environ.get("ADAPTER_PERSON_KEY", "").encode(),
                      hashlib.sha256).hexdigest()
INTERNAL_HOST = urlsplit(os.environ.get("SERVICES_INTERNAL_URL", "")).hostname or ""
# 127.0.0.1, for the check of its health; and those by which LibreChat, its proxy and the executors ask it (compose.yaml).
ALLOWED_HOSTS = [_address.hostname, "127.0.0.1", "door", "services", *([INTERNAL_HOST] if INTERNAL_HOST else [])]
DATA_UPLOAD_MAX_MEMORY_SIZE = 100 * 1024 * 1024         # of what is read whole: the audio that an executor sends to a model
ROOT_URLCONF = "services_container.urls"
INSTALLED_APPS = ["django.contrib.contenttypes", "django.contrib.auth", "django.contrib.sessions", "services_container",
                  "services_container.jobs", *INSTALLED_APPS]
MIDDLEWARE = [*MIDDLEWARE, "django.contrib.sessions.middleware.SessionMiddleware", "django.contrib.auth.middleware.AuthenticationMiddleware"]

# What the services that make images, voice, video and music ask of the platform, with the names of queve (offers.py).
FILE_MAX_BYTES = int(os.environ.get("SERVICES_FILE_MB") or 500) * 1024 * 1024
JOBS_LONG_MODELS = offers.long_models(os.environ)
MEDIA_MODELS = offers.models(os.environ)
if os.environ.get("ADAPTER_SOURCE", "fixed") == "nano" or os.environ.get("SERVICES_VOICES"):
    JOBS_TTS_VOICES = offers.voices(os.environ)
    JOBS_TTS_DEFAULT_VOICE = next((voice for voice, _ in JOBS_TTS_VOICES), "")
# How long whoever orders what goes in a batch may wait, for the services that say it by themselves: the audio overview of a notebook, and
# many images or a long voice in their pages, which make at once what is short.
JOBS_TTS_WAITS = MEDIA_WAITS = lazy(lambda: texts.WAITS, str)() if offers.in_batches(os.environ) else ""
# What «Documentos» does without a tool that is not here (jobs/executors.py).
JOBS_DOCUMENTS_REFERENCES = "grobid" in [tool.partition("=")[0].strip() for tool in os.environ.get("SERVICES_TOOLS", "").split(",")]
if os.environ.get("ADAPTER_SOURCE", "fixed") == "nano":
    MEDIA_SPEECH_AT_ONCE = offers.VOICE_AT_ONCE

# The session, in the database, only for the frame: a service never sees it (queve_service.web.without_session). Lax, and not
# Strict, because the return from Keycloak comes from another site.
SESSION_COOKIE_AGE = 8 * 3600
SESSION_COOKIE_SECURE = CSRF_COOKIE_SECURE = SECURE = _address.scheme == "https"
SESSION_COOKIE_NAME, CSRF_COOKIE_NAME = (f"{'__Host-' if SECURE else ''}services_{name}" for name in ("session", "csrf"))
SESSION_COOKIE_HTTPONLY = True
# An own page of a service (queve_service.pages) reads the token of its cookie, as in queve, to ask its token of context: of the service.
CSRF_COOKIE_HTTPONLY = False
CONTEXT_TOKEN_OF_SERVICE = True
SESSION_COOKIE_SAMESITE = CSRF_COOKIE_SAMESITE = "Lax"
LOGIN_REDIRECT_URL = LOGOUT_REDIRECT_URL = "/"

# The sign-in with Keycloak (signin.py), when it has the accounts. Its browser addresses, and those that this process asks.
KEYCLOAK = os.environ.get("ADAPTER_SOURCE", "fixed") == "nano"
APPLICATIONS_URL = os.environ.get("ADAPTER_APPLICATIONS_URL", "").strip().rstrip("/")
if APPLICATIONS_URL and not KEYCLOAK:
    raise RuntimeError("ADAPTER_APPLICATIONS_URL: only with ADAPTER_SOURCE=nano")
AUTHENTICATION_BACKENDS = ["django.contrib.auth.backends.ModelBackend"]
if KEYCLOAK:
    AUTHENTICATION_BACKENDS = ["services_container.signin.Keycloak"]
    INSTALLED_APPS.append("mozilla_django_oidc")
    _realm = f"/realms/{needed('ADAPTER_KEYCLOAK_REALM')}"
    _inside = needed("ADAPTER_KEYCLOAK_URL").rstrip("/") + _realm
    OIDC_ISSUER = (os.environ.get("ADAPTER_KEYCLOAK_PUBLIC_URL") or needed("ADAPTER_KEYCLOAK_URL")).rstrip("/") + _realm
    OIDC_OP_AUTHORIZATION_ENDPOINT = f"{OIDC_ISSUER}/protocol/openid-connect/auth"
    OIDC_OP_LOGOUT_ENDPOINT = f"{OIDC_ISSUER}/protocol/openid-connect/logout"
    OIDC_OP_TOKEN_ENDPOINT = f"{_inside}/protocol/openid-connect/token"
    OIDC_OP_USER_ENDPOINT = f"{_inside}/protocol/openid-connect/userinfo"
    OIDC_OP_JWKS_ENDPOINT = f"{_inside}/protocol/openid-connect/certs"
    OIDC_RP_CLIENT_ID = needed("ADAPTER_KEYCLOAK_CLIENT")
    OIDC_RP_CLIENT_SECRET = needed("ADAPTER_KEYCLOAK_SECRET")
    OIDC_RP_SIGN_ALGO = "RS256"
    OIDC_RP_SCOPES = "openid email profile"
    OIDC_USE_PKCE = True
    OIDC_TIMEOUT = 10
    OIDC_STORE_ID_TOKEN = True              # to leave Keycloak too (signin.logout_url)
    OIDC_CALLBACK_CLASS = "services_container.signin.Callback"
    OIDC_OP_LOGOUT_URL_METHOD = "services_container.signin.logout_url"
    LOGIN_REDIRECT_URL_FAILURE = "/?error=sign-in"
