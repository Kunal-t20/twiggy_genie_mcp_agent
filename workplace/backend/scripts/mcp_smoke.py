"""Interactive Streamable HTTP smoke check for a running Twiggy backend."""

import argparse
import asyncio
import sys

import httpx
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client

MANDATORY_TOOLS = {
    "search_restaurants",
    "get_menu",
    "add_to_cart",
    "view_cart",
    "preview_order",
    "place_order",
    "track_order",
    "cancel_order",
}


async def call(session: ClientSession, name: str, /, **arguments):
    result = await session.call_tool(name, arguments)
    if result.isError or result.structuredContent is None:
        details = result.structuredContent or {}
        raise RuntimeError(
            f"{name} failed ({details.get('code', 'NO_STRUCTURED_RESULT')})"
        )
    return result.structuredContent


async def run(base_url: str, preview_only: bool, cancel: bool) -> None:
    async with httpx.AsyncClient(
        base_url=base_url, follow_redirects=False, timeout=15
    ) as http:
        response = await http.post(
            "/api/eval/token",
            json={
                "diet": "veg",
                "allergens": ["peanut"],
                "city": "Bengaluru",
                "budget": 500,
            },
        )
        response.raise_for_status()
        headers = {"Authorization": f"Bearer {response.json()['token']}"}

    async with (
        httpx.AsyncClient(
            headers=headers, follow_redirects=False, timeout=15
        ) as transport_http,
        streamable_http_client(
            f"{base_url}/mcp", http_client=transport_http
        ) as transport,
        ClientSession(transport[0], transport[1]) as session,
    ):
        initialized = await session.initialize()
        tools = {tool.name for tool in (await session.list_tools()).tools}
        if missing := MANDATORY_TOOLS - tools:
            raise RuntimeError(f"Missing required tools {sorted(missing)}")
        print(
            f"Initialized MCP {initialized.protocolVersion}; found {len(tools)} tools."
        )
        found = await call(session, "search_restaurants", max_price=500, limit=5)
        if not found["items"]:
            raise RuntimeError(
                "No matching dishes. Seed the catalog before running the smoke check."
            )
        match = found["items"][0]
        menu = await call(
            session, "get_menu", restaurant_id=match["restaurant"]["id"], max_price=500
        )
        choices = menu["items"]
        if not menu["restaurant"]["is_open"] or not choices:
            raise RuntimeError("No available menu items.")
        dish = choices[0]
        await call(session, "add_to_cart", dish_id=dish["id"], quantity=1)
        cart = await call(session, "view_cart")
        preview = await call(session, "preview_order")
        print(f"Checkout at {preview['restaurant']['name']!r}")
        for item in preview["items"]:
            print(
                f"  {item['quantity']} x {item['name']!r} at INR {item['unit_price']}"
            )
        print(
            f"Total INR {preview['total']}; ETA {preview['eta']['minutes']} min; "
            f"delivery {preview['delivery']['address']!r}; budget INR {cart['budget']['effective_budget']}; "
            f"warnings {preview['warnings']}; expires {preview['expires_at']}."
        )
        if preview_only:
            return
        if preview["additional_confirmation_required"]:
            raise RuntimeError(
                "This checkout requires a second human approval. Use the documented approval flow."
            )
        if (
            not sys.stdin.isatty()
            or input("Type PLACE to approve this simulated order: ") != "PLACE"
        ):
            print("Placement requires interactive approval.")
            return
        placed = await call(
            session, "place_order", confirmation_id=preview["confirmation_id"]
        )
        tracked = await call(session, "track_order", order_id=placed["id"])
        print(f"Order {placed['id']} is {tracked['status']}.")
        if (
            cancel
            and tracked["cancellation_eligible"]
            and input("Type CANCEL to cancel this order: ") == "CANCEL"
        ):
            result = await call(session, "cancel_order", order_id=placed["id"])
            print(f"Order status: {result['status']}.")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url", default="http://127.0.0.1:8000")
    parser.add_argument("--preview-only", action="store_true")
    parser.add_argument("--cancel", action="store_true")
    options = parser.parse_args()
    target = httpx.URL(options.base_url)
    if target.scheme != "https" and not (
        target.scheme == "http" and target.host in {"127.0.0.1", "localhost", "::1"}
    ):
        parser.error("Use HTTPS for a remote MCP endpoint.")
    asyncio.run(run(options.base_url.rstrip("/"), options.preview_only, options.cancel))


if __name__ == "__main__":
    main()
