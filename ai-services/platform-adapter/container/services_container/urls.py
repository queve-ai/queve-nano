"""The addresses of the container: the API of its services, the sign-in, what the frame asks and its page. Not the internal routes
of the services (their calls back): what would call them is in this process."""

from django.conf import settings
from django.urls import include, path
from queve_service.deployed.urls import health, of_services

from . import federated, views
from .jobs import views as jobs

urlpatterns = [
    path("health", health),
    *of_services("urls"),
    *([path("sign-in/", include("mozilla_django_oidc.urls"))] if settings.KEYCLOAK else [path("sign-in/password", views.password)]),
    # Where an own page of a service takes who has not signed in (@queve/ui-kit, ownPage.ts), as in queve.
    path("login/authenticate/", views.to_sign_in),
    path("sign-out", views.sign_out),
    # The application of a service with its own sign-in, for the chat LibreChat (federated.py).
    path("oauth/<str:service>/.well-known/openid-configuration", federated.discovery),
    path("oauth/<str:service>/jwks", federated.jwks),
    path("oauth/<str:service>/authorize", federated.authorize),
    path("oauth/<str:service>/token", federated.token),
    path("oauth/<str:service>/userinfo", federated.userinfo),
    path("applications/<str:service>/gate", federated.gate),
    path("v1/<path:rest>", federated.models),
    path("frame/state", views.state),
    path("frame/keys", views.add_key),
    path("frame/keys/<str:project>", views.remove_key),
    path("frame/jobs", jobs.mine),
    path("frame/jobs/<str:job>", jobs.one),
    path("frame/jobs/<str:job>/cancel", jobs.cancel),
    path("frame/jobs/<str:job>/go-on", jobs.go_on),
    path("frame/jobs/<str:job>/delete", jobs.delete),
    path("frame/jobs/<str:job>/result", jobs.result),
    path("frame/jobs/<str:job>/images/<int:n>", jobs.image),
    # Where @queve/ui-kit asks it (contextToken.ts), as in queve.
    path("api/queve/v1/me/context-token", views.context_token),
    # The jobs and the files (jobs/api.py).
    path("api/queve/v1/jobs", jobs.api),
    path("api/queve/v1/jobs/<path:rest>", jobs.api),
    path("api/openai/v1/files", jobs.api),
    path("api/openai/v1/images/generations", jobs.api),
    path("api/openai/v1/audio/speech", jobs.api),
    path("api/openai/v1/batches", jobs.api),
    path("api/openai/v1/batches/<path:rest>", jobs.api),
    path("api/openai/v1/files/<path:rest>", jobs.api),
    # What an executor reads, leaves and asks of its part (jobs/executors.py).
    path("work/<str:token>/input", jobs.part_input),
    path("work/<str:token>/output", jobs.part_output),
    path("work/<str:token>/v1/<path:route>", jobs.part_model),
    path("api/<path:rest>", views.lacking),
    path("", views.page),
    path("p/<path:rest>", views.page),
]
