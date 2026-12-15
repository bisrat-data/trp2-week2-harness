"""Manual check: call all four front-door tools against a running front door.
Usage: python tests/try_tools.py http://127.0.0.1:8000/mcp
"""
import asyncio, sys, json
from mcp.client.streamable_http import streamable_http_client
from mcp import ClientSession
async def call(s, name, args):
    r = await s.call_tool(name, args)
    return r.structured_content or json.loads(r.content[0].text) if not r.is_error else ("ERROR", r.content)
async def main(url):
    async with streamable_http_client(url) as (r, w, *_):
        async with ClientSession(r, w) as s:
            await s.initialize()
            print([t.name for t in (await s.list_tools()).tools])
            o = {"order_id":"o1","run_id":"r1","kind":"new_product","client_name":"Halden","request_text":"x",
                 "world":{"mcp_url":"u","factory_token":"f","app_token":"a","expires_at":"e"},"virtual_now":"2026-12-14T09:00:00Z"}
            print(await call(s,"submit_order",o)); print(await call(s,"submit_order",o))
            await asyncio.sleep(0.3)
            print(await call(s,"order_status",{"order_id":"o1"}))
            d = {"product_id":"prod-o1","request_id":"q1","kind":"ticket.created","virtual_now":"v","payload":{"a":1}}
            print(*(await asyncio.gather(call(s,"deliver",d), call(s,"deliver",d))), sep="\n")
asyncio.run(main(sys.argv[1]))
