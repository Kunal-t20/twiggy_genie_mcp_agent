import json
from collections.abc import AsyncGenerator
from typing import Any

Event = tuple[str, dict[str, Any]]


async def encode_sse(events: AsyncGenerator[Event]) -> AsyncGenerator[str]:
    sequence = 0
    turn_id = ""
    try:
        async for kind, data in events:
            if kind == "heartbeat":
                yield ": keep-alive\n\n"
            else:
                if kind == "message_start":
                    turn_id = data["turn_id"]
                sequence += 1
                event_id = f"id: {turn_id}:{sequence}\n" if turn_id else ""
                yield f"event: {kind}\n{event_id}data: {json.dumps(data, ensure_ascii=False, default=str)}\n\n"
    finally:
        await events.aclose()
