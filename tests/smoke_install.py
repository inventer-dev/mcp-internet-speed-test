"""Smoke-test the installed console entry point over MCP stdio."""

import asyncio
import json
import shutil
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


class Probe(BaseHTTPRequestHandler):
    hits = 0

    def do_GET(self):
        type(self).hits += 1
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b"ok")


async def smoke(url):
    command = shutil.which("mcp-internet-speed-test")
    assert command, "Installed MCP entry point not found on PATH"
    async with asyncio.timeout(25):
        async with stdio_client(StdioServerParameters(command=command)) as (read, write):
            async with ClientSession(read, write) as session:
                info = await session.initialize()
                assert info.serverInfo.name == "internet_speed_test"
                tools = (await session.list_tools()).tools
                assert {tool.name for tool in tools} == {
                    "measure_download_speed", "measure_upload_speed", "measure_latency",
                    "measure_jitter", "get_server_info", "run_complete_test",
                }
                result = await session.call_tool("measure_latency", {"url": url, "samples": 3})
                assert not result.isError, result
                data = result.structuredContent or json.loads(result.content[0].text)
                assert data["samples"] == Probe.hits == 3
                assert data["unit"] == "ms"
                assert 0 <= data["min_latency"] <= data["max_latency"]


if __name__ == "__main__":
    with ThreadingHTTPServer(("127.0.0.1", 0), Probe) as http:
        thread = threading.Thread(target=http.serve_forever, daemon=True)
        thread.start()
        try:
            asyncio.run(smoke(f"http://127.0.0.1:{http.server_port}/probe"))
        finally:
            http.shutdown()
            thread.join()
