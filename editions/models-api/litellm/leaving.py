"""When this gateway is replaced, it answers everything that has arrived before it leaves.

Its web server, Uvicorn, closes the connections that it has not read yet, and with several processes
the main one goes on taking new ones that nobody will answer. The entry cannot ask again: a question
that costs may have started.
"""

import asyncio
import contextlib
import os
import socket
from typing import Any

from litellm.integrations.custom_logger import CustomLogger
from uvicorn.server import Server

SECONDS = 1  # for what is on its way in the connections that are already open
leave = Server.shutdown


def close(server: asyncio.Server) -> list[socket.socket]:
    """From here on, the entry goes to the new one. Return who had arrived, and nobody had seen."""
    waiting = []
    for listening in server.sockets:
        # Also for the other processes, which share it. To close it is only for this one.
        with socket.socket(fileno=os.dup(listening.fileno())) as shared:
            with contextlib.suppress(OSError):  # there is nobody else
                while True:
                    waiting.append(shared.accept()[0])
            with contextlib.suppress(OSError):  # another process has done it
                shared.shutdown(socket.SHUT_RDWR)
    server.close()
    return waiting


async def shutdown(self: Server, sockets: list[socket.socket] | None = None) -> None:
    def protocol() -> Any:
        return self.config.http_protocol_class(  # type: ignore[operator, call-arg]
            config=self.config, server_state=self.server_state, app_state=self.lifespan.state
        )

    for connection in [found for server in self.servers for found in close(server)]:
        connection.setblocking(False)
        await asyncio.get_running_loop().connect_accepted_socket(protocol, connection)
    await asyncio.sleep(SECONDS)
    await leave(self, sockets)


Server.shutdown = shutdown  # type: ignore[method-assign]

hook = CustomLogger()  # LiteLLM only loads this file for something like this
