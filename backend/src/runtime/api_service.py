"""Uvicorn service with a private, graceful supervisor stop signal."""

import asyncio

import uvicorn

from src.config import settings
from src.runtime.lifecycle import signalled


async def main():
    server = uvicorn.Server(uvicorn.Config("src.main:app", host="127.0.0.1", port=settings.port,
                                          timeout_graceful_shutdown=8))

    async def watch():
        while not server.should_exit:
            if signalled(settings, "stop-api"):
                server.should_exit = True
                return
            await asyncio.sleep(0.1)

    watcher = asyncio.create_task(watch())
    try:
        await server.serve()
    finally:
        watcher.cancel()
        await asyncio.gather(watcher, return_exceptions=True)


if __name__ == "__main__":
    asyncio.run(main())
