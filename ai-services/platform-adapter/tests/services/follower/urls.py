from django.http import JsonResponse
from django.urls import path
from queve_service import MEMBER

from .internal import service


@service.route(GET=MEMBER, keys=True)
def hello(request, ctx, ref):
    return JsonResponse({"project": ctx.project_or_refusal().id})


urlpatterns = [path("api/queve/v1/projects/<str:ref>/hello", hello)]
