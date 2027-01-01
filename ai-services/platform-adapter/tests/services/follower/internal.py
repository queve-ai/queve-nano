from keeper.service import ORDERS, heard
from queve_service import Service

service = Service("follower")


@service.receiver.event("note.kept")
def kept(event):
    if (ORDERS / "deaf").exists():
        raise RuntimeError("it does not hear")
    heard("follower", event.type, project=event.project, **event.data)
