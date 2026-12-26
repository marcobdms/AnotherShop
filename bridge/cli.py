#!/usr/bin/env python3
"""Cliente de linea de comandos del puente, para la rutina de Claude (solo biblioteca estandar).

Variables de entorno: BRIDGE_URL (https://.../mcp) y BRIDGE_TOKEN_CLAUDE.

  python bridge/cli.py estado
  python bridge/cli.py listar [pendiente|procesada|rechazada]
  python bridge/cli.py obtener <id>
  python bridge/cli.py marcar <id> <procesada|rechazada> "<nota>"
"""
import json
import os
import sys
import urllib.error
import urllib.request


def call(name: str, arguments: dict) -> str:
    url, token = os.environ.get("BRIDGE_URL", ""), os.environ.get("BRIDGE_TOKEN_CLAUDE", "")
    if not url or not token:
        sys.exit("faltan BRIDGE_URL y/o BRIDGE_TOKEN_CLAUDE")
    body = json.dumps(
        {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": name, "arguments": arguments}}
    ).encode()
    req = urllib.request.Request(
        url,
        data=body,
        headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json", "Accept": "application/json"},
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            reply = json.load(resp)
    except urllib.error.HTTPError as exc:
        sys.exit(f"HTTP {exc.code}: {exc.read().decode()[:200]}")
    result = reply.get("result", {})
    text = result.get("content", [{}])[0].get("text", json.dumps(reply))
    if result.get("isError"):
        sys.exit(text)
    return text


def main(argv: list[str]) -> None:
    if not argv:
        sys.exit(__doc__)
    cmd, rest = argv[0], argv[1:]
    if cmd == "estado":
        out = call("estado_seguridad", {})
    elif cmd == "listar":
        out = call("listar_propuestas", {"estado": rest[0]} if rest else {})
    elif cmd == "obtener" and len(rest) == 1:
        out = call("obtener_propuesta", {"id": rest[0]})
    elif cmd == "marcar" and len(rest) == 3:
        out = call("marcar_propuesta", {"id": rest[0], "estado": rest[1], "nota": rest[2]})
    else:
        sys.exit(__doc__)
    print(json.dumps(json.loads(out), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main(sys.argv[1:])
