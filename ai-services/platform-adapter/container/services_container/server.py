"""The worker of gunicorn of the container. At its end, the one of gunicorn waits for the connections that are open though nobody asks
anything in them, and the proxy in front keeps them: each stop took all of --graceful-timeout. Those are closed at once here, and
what is being answered is still waited for."""

from gunicorn.workers.gthread import ThreadWorker

LOOK = 0.5      # seconds: how often it looks, as it ends, if something has been answered


class Worker(ThreadWorker):
    def wait_for_and_dispatch_events(self, timeout):
        if not self.alive:
            timeout = min(timeout, LOOK)
        super().wait_for_and_dispatch_events(timeout)

    def murder_keepalived(self):
        if not self.alive:
            for idle in self.keepalived_conns:
                idle.timeout = 0
        super().murder_keepalived()
