import json
from collections.abc import AsyncGenerator
from typing import Any

Event = tuple[str, dict[str, Any]]


async def encode_sse(events: AsyncGenerator[Event]) -> AsyncGenerator[str]:
    try:
        async for kind, data in events:
            if kind == "heartbeat":
                yield ": keep-alive\n\n"
            else:
                yield f"event: {kind}\ndata: {json.dumps(data, ensure_ascii=False, default=str)}\n\n"
    finally:
        await events.aclose()
