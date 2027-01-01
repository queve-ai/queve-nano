"""What the SDK keeps in the database of each service (its tables, apps.py): the outbox of the events of the service
(outbox.py, PendingEvent) and the events that made a process forget what it kept (forgets.py, ForgottenEvent), with
its migration, which only adds. A service puts this app in its INSTALLED_APPS (queve and the standalone mode already
do); without it, the process fails as it starts (web.require_state)."""
