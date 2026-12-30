#!/usr/bin/env python3
"""Cliente de linea de comandos de la pasarela (solo biblioteca estandar).

Variables de entorno: GATEWAY_URL (https://...) y GATEWAY_TOKEN.

  python agent_gateway/cli.py prenda <id>
  python agent_gateway/cli.py clientes "<nombre>"
  python agent_gateway/cli.py cliente <cliente_id>
  python agent_gateway/cli.py ref "<referencia>"
  python agent_gateway/cli.py registro <proposal_id>
  python agent_gateway/cli.py crear-cliente <proposal_id> "<nombre>" [--forzar]
  python agent_gateway/cli.py venta  <archivo.json | ->     # JSON del cuerpo de POST /v1/ventas
  python agent_gateway/cli.py abono  <archivo.json | ->     # JSON del cuerpo de POST /v1/abonos
  python agent_gateway/cli.py stock  <archivo.json | ->     # POST /v1/correcciones/stock
  python agent_gateway/cli.py talla  <archivo.json | ->     # POST /v1/correcciones/talla
  python agent_gateway/cli.py disponibilidad <archivo.json | ->  # POST /v1/correcciones/disponibilidad
  python agent_gateway/cli.py devolucion <archivo.json | ->  # POST /v1/correcciones/devolucion
"""
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request


def request(method: str, path: str, body: dict | None = None) -> None:
    base, token = os.environ.get("GATEWAY_URL", "").rstrip("/"), os.environ.get("GATEWAY_TOKEN", "")
    if not base or not token:
        sys.exit("faltan GATEWAY_URL y/o GATEWAY_TOKEN")
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(
        base + path,
        data=data,
        method=method,
        headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json", "Accept": "application/json"},
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            status, payload = resp.status, resp.read().decode()
    except urllib.error.HTTPError as exc:
        status, payload = exc.code, exc.read().decode()
    try:
        pretty = json.dumps(json.loads(payload), ensure_ascii=False, indent=2)
    except ValueError:
        pretty = payload
    print(f"HTTP {status}\n{pretty}")
    if status >= 400:
        sys.exit(1)


def load(arg: str) -> dict:
    return json.load(sys.stdin if arg == "-" else open(arg, encoding="utf-8"))


def main(argv: list[str]) -> None:
    if not argv:
        sys.exit(__doc__)
    cmd, rest = argv[0], argv[1:]
    q = urllib.parse.quote
    if cmd == "prenda" and len(rest) == 1:
        request("GET", f"/v1/prendas/{q(rest[0])}")
    elif cmd == "clientes" and len(rest) == 1:
        request("GET", f"/v1/clientes?q={q(rest[0])}")
    elif cmd == "cliente" and len(rest) == 1:
        request("GET", f"/v1/clientes/{q(rest[0])}")
    elif cmd == "ref" and len(rest) == 1:
        request("GET", f"/v1/referencias?ref={q(rest[0])}")
    elif cmd == "registro" and len(rest) == 1:
        request("GET", f"/v1/propuestas/{q(rest[0])}/registro")
    elif cmd == "crear-cliente" and len(rest) in (2, 3):
        request("POST", "/v1/clientes", {"proposal_id": rest[0], "nombre": rest[1], "forzar": "--forzar" in rest[2:]})
    elif cmd == "venta" and len(rest) == 1:
        request("POST", "/v1/ventas", load(rest[0]))
    elif cmd == "abono" and len(rest) == 1:
        request("POST", "/v1/abonos", load(rest[0]))
    elif cmd in ("stock", "talla", "disponibilidad", "devolucion") and len(rest) == 1:
        request("POST", f"/v1/correcciones/{cmd}", load(rest[0]))
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main(sys.argv[1:])
