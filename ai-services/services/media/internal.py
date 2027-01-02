"""The calls back of queve to the general services of media (config/api/queve-hooks-v1.yaml), under
/internal/media/v1/hooks/: its events, what is left of a project, its buttons, its periodic task and the hooks of its
types of job (service.py)."""

from .service import service

urlpatterns = service.hook_urls()
