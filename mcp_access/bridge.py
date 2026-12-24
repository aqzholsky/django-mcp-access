"""Claude Desktop reaches remote connectors from Anthropic's cloud, so a VPN-only server needs
this stdio server on the employee's machine: it forwards each JSON-RPC line to /mcp/ over the VPN.

    MCP_ACCESS_URL=https://admin.example.com/mcp/ MCP_ACCESS_TOKEN=mcp_... python -m mcp_access.bridge
"""

import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request

TIMEOUT_SECONDS = 60
# Plain http would send the token in clear text; only a local dev server is exempt.
LOOPBACK_HOSTS = {"localhost", "127.0.0.1", "::1"}


def forward(line, url, token):
    request = urllib.request.Request(
        url,
        data=line.encode("utf-8"),
        method="POST",
        headers={"Content-Type": "application/json", "Authorization": f"Bearer {token}"},
    )
    with urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS) as response:  # noqa: S310
        return response.read().decode("utf-8")


def error_reply(request_id, message):
    return json.dumps({"jsonrpc": "2.0", "id": request_id, "error": {"code": -32000, "message": message}})


def handle(line, url, token):
    try:
        request_id = json.loads(line).get("id")
    except (ValueError, AttributeError):
        request_id = None
    try:
        body = forward(line, url, token)
    except urllib.error.HTTPError as exc:
        reason = "token rejected: issue a new one at /admin/mcp-token/" if exc.code == 401 else f"HTTP {exc.code}"
        return error_reply(request_id, f"MCP server: {reason}") if request_id is not None else None
    except (urllib.error.URLError, TimeoutError) as exc:
        # The reason names the host, never the token; it is all the employee needs to check the VPN.
        reason = getattr(exc, "reason", exc)
        return error_reply(request_id, f"MCP server unreachable: {reason}") if request_id is not None else None
    return body or None


def serve(stdin, stdout, url, token):
    for line in stdin:
        line = line.strip()
        if not line:
            continue
        reply = handle(line, url, token)
        if reply:
            stdout.write(reply.strip() + "\n")
            stdout.flush()


def main():
    url, token = os.environ.get("MCP_ACCESS_URL"), os.environ.get("MCP_ACCESS_TOKEN")
    if not url or not token:
        sys.exit("Set MCP_ACCESS_URL and MCP_ACCESS_TOKEN")
    if not url.startswith("https://") and urllib.parse.urlsplit(url).hostname not in LOOPBACK_HOSTS:
        sys.exit("MCP_ACCESS_URL must be https://")
    serve(sys.stdin, sys.stdout, url, token)


if __name__ == "__main__":
    main()
