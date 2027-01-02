"""The internal routes of the service: the calls back of queve (service.py; config/api/queve-hooks-v1.yaml), under
/internal/hello/v1/hooks/."""

from . import service

urlpatterns = service.service.hook_urls()
