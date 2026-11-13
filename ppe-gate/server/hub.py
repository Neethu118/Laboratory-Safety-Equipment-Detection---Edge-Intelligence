"""Live updates: connected dashboards and a broadcast function."""
import asyncio
import logging

log = logging.getLogger("server.ws")
_clients = set()


def add(ws):
    _clients.add(ws)
    log.info("dashboard connected (%d open)", len(_clients))


def remove(ws):
    _clients.discard(ws)
    log.info("dashboard disconnected (%d open)", len(_clients))


async def broadcast(message):
    """Send to every connected dashboard; a slow or broken one is dropped, never waited on for long."""
    if not _clients:
        return

    async def send(ws):
        try:
            await asyncio.wait_for(ws.send_json(message), timeout=3)
            return None
        except Exception:
            return ws

    for ws in await asyncio.gather(*[send(w) for w in list(_clients)]):
        if ws is not None:
            _clients.discard(ws)
