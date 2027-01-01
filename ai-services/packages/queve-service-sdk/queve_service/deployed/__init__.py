"""Services of the SDK in a process of their own, deployed apart from queve against a platform given by its address
(docs/design/platform-adapter.md, 5): their settings of Django and their addresses. In queve, the services host runs them.

    QUEVE_SERVICE=<its app> … gunicorn "django.core.wsgi:get_wsgi_application()"     (platform-adapter/service.Dockerfile)
"""
