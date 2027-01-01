"""The calls back of queve (config/api/queve-hooks-v1.yaml), under /internal/summary_page/v1/hooks/: those of its type
of job (create and on_merge), its button in «AI services» (contributions) and the events that make its SDK forget what
it keeps (the context of each person)."""

from . import service

urlpatterns = service.service.hook_urls()
