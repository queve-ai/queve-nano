"""The calls back of queve (config/api/queve-hooks-v1.yaml), under /internal/summary_now/v1/hooks/: it consumes no
event, but its SDK still gets those that make it forget what it keeps (the context of each person)."""

from . import service

urlpatterns = service.service.hook_urls()
