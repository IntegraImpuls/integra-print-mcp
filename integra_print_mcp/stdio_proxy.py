"""stdio adapter for clients that speak newline JSON-RPC.

Each message is forwarded to the office MCP with the bearer from a file.
A session id is kept and sent back. If the server opens an elicitation card
over SSE, this process writes that request to stdout and posts the client's
reply. A text line from the model is never treated as consent.
"""
from __future__ import annotations

import json
import os
import select
import sys
from pathlib import Path
from urllib.parse import urlparse
from http.client import HTTPConnection


def _connection(url: str) -> tuple[HTTPConnection, str]:
    parsed = urlparse(url)
    port = parsed.port or (443 if parsed.scheme == "https" else 80)
    return HTTPConnection(parsed.hostname, port, timeout=120), parsed.path or "/mcp"


def _post(url: str, token: str, payload: bytes, session: str) -> tuple[str, str, object]:
    conn, path = _connection(url)
    headers = {
        "Authorization": "Bearer " + token,
        "Content-Type": "application/json",
        "Accept": "application/json, text/event-stream",
    }
    if session:
        headers["Mcp-Session-Id"] = session
    conn.request("POST", path, body=payload, headers=headers)
    response = conn.getresponse()
    sid = response.getheader("Mcp-Session-Id") or session
    ctype = response.getheader("Content-Type") or ""
    return ctype, sid, response


def _read_event(response) -> dict | None:
    data = []
    while True:
        line = response.fp.readline()
        if not line:
            return None
        if line in {b"\n", b"\r\n"}:
            break
        if line.startswith(b"data:"):
            data.append(line[5:].strip())
    if not data:
        return None
    try:
        return json.loads(b"\n".join(data).decode())
    except json.JSONDecodeError:
        return None


def _relay(url: str, token: str, response, session: str) -> bytes:
    while True:
        message = _read_event(response)
        if not message:
            return b""
        if message.get("method") == "elicitation/create":
            sys.stdout.write(json.dumps(message, ensure_ascii=False) + "\n")
            sys.stdout.flush()
            ready, _, _ = select.select([sys.stdin], [], [], 90)
            if ready:
                reply = sys.stdin.readline().strip()
                if reply:
                    _ctype, _sid, follow = _post(url, token, reply.encode(), session)
                    follow.read()
                    follow.close()
            continue
        if "result" in message or "error" in message:
            return json.dumps(message, ensure_ascii=False).encode()


def main() -> None:
    url = os.environ.get("PRINT_MCP_URL", "http://127.0.0.1:8092/mcp")
    token_path = Path(os.environ.get("PRINT_MCP_TOKEN_FILE", ""))
    token = token_path.read_text().strip() if token_path.is_file() else ""
    session = ""
    for line in sys.stdin:
        raw = line.strip()
        if not raw:
            continue
        try:
            ctype, session, response = _post(url, token, raw.encode(), session)
            if "text/event-stream" in ctype:
                body = _relay(url, token, response, session)
                response.close()
            else:
                body = response.read()
                response.close()
        except Exception as exc:
            try:
                message = json.loads(raw)
                msg_id = message.get("id")
            except json.JSONDecodeError:
                msg_id = None
            body = json.dumps({
                "jsonrpc": "2.0",
                "id": msg_id,
                "error": {"code": -32000, "message": "MCP не ответил: " + type(exc).__name__},
            }).encode()
        if body:
            sys.stdout.write(body.decode().strip() + "\n")
            sys.stdout.flush()


if __name__ == "__main__":
    main()
