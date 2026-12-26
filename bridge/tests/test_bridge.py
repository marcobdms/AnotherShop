import os
import sys

os.environ["BRIDGE_TESTING"] = "1"
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import pytest
from fastapi.testclient import TestClient

from app.main import SUPPORTED_PROTOCOLS, create_app

MUSE = "m" * 40
CLAUDE = "c" * 40


@pytest.fixture()
def client(tmp_path):
    app = create_app(str(tmp_path / "b.db"), {"muse": MUSE, "claude": CLAUDE})
    return TestClient(app)


def rpc(client, token, method, params=None, rid=1, raw=False):
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    body = {"jsonrpc": "2.0", "id": rid, "method": method}
    if params is not None:
        body["params"] = params
    resp = client.post("/mcp", json=body, headers=headers)
    return resp if raw else resp.json()


def call(client, token, name, args):
    out = rpc(client, token, "tools/call", {"name": name, "arguments": args})
    result = out["result"]
    import json

    text = result["content"][0]["text"]
    return result["isError"], (text if result["isError"] else json.loads(text))


VENTA = {
    "idempotency_key": "venta-2026-12-26-001",
    "fecha_mensaje": "2026-12-26",
    "cliente": "Andrea",
    "items": [{"id_prenda": "415", "talla": "L", "precio_mensaje": 20, "precio_catalogo": 20, "seguridad": "alta"}],
    "abono": {"monto": 25, "moneda": "usdt", "referencia": "ORD-1"},
}


def test_requires_valid_token(client):
    assert rpc(client, None, "ping", raw=True).status_code == 401
    assert rpc(client, "x" * 40, "ping", raw=True).status_code == 401
    assert rpc(client, MUSE, "ping", raw=True).status_code == 200


def test_tokens_must_be_strong_and_distinct(tmp_path):
    with pytest.raises(RuntimeError):
        create_app(str(tmp_path / "a.db"), {"muse": "corto", "claude": CLAUDE})
    with pytest.raises(RuntimeError):
        create_app(str(tmp_path / "a.db"), {"muse": MUSE, "claude": MUSE})


def test_initialize_negotiates_protocol(client):
    for version in SUPPORTED_PROTOCOLS:
        out = rpc(client, MUSE, "initialize", {"protocolVersion": version, "capabilities": {}})
        assert out["result"]["protocolVersion"] == version
        assert "tools" in out["result"]["capabilities"]
    out = rpc(client, MUSE, "initialize", {"protocolVersion": "1999-01-01"})
    assert out["result"]["protocolVersion"] == SUPPORTED_PROTOCOLS[0]


def test_notification_gets_202_and_get_is_405(client):
    resp = client.post(
        "/mcp",
        json={"jsonrpc": "2.0", "method": "notifications/initialized"},
        headers={"Authorization": f"Bearer {MUSE}"},
    )
    assert resp.status_code == 202
    assert client.get("/mcp", headers={"Authorization": f"Bearer {MUSE}"}).status_code == 405


def test_no_redirects_on_mcp_path(client):
    resp = client.post(
        "/mcp", json={"jsonrpc": "2.0", "id": 1, "method": "ping"},
        headers={"Authorization": f"Bearer {MUSE}"}, follow_redirects=False,
    )
    assert resp.status_code == 200


def test_tools_list_depends_on_role(client):
    muse = {t["name"] for t in rpc(client, MUSE, "tools/list")["result"]["tools"]}
    claude = {t["name"] for t in rpc(client, CLAUDE, "tools/list")["result"]["tools"]}
    assert muse == {"proponer_venta", "proponer_abono", "mis_propuestas"}
    assert claude == {"listar_propuestas", "obtener_propuesta", "marcar_propuesta"}


def test_role_cannot_call_other_roles_tools(client):
    is_err, msg = call(client, MUSE, "marcar_propuesta", {"id": "x", "estado": "procesada", "nota": "n"})
    assert is_err and "no permitida" in msg
    is_err, msg = call(client, CLAUDE, "proponer_venta", VENTA)
    assert is_err and "no permitida" in msg


def test_create_list_and_process_flow(client):
    is_err, created = call(client, MUSE, "proponer_venta", VENTA)
    assert not is_err and created["estado"] == "pendiente" and created["duplicada"] is False

    is_err, mine = call(client, MUSE, "mis_propuestas", {})
    assert mine["total"] == 1 and mine["propuestas"][0]["id"] == created["id"]

    is_err, pending = call(client, CLAUDE, "listar_propuestas", {})
    assert pending["total"] == 1 and "NO confiable" in pending["aviso"]
    pid = pending["propuestas"][0]["id"]

    is_err, done = call(client, CLAUDE, "marcar_propuesta", {"id": pid, "estado": "procesada", "nota": "ok"})
    assert not is_err and done["estado"] == "procesada"
    is_err, again = call(client, CLAUDE, "marcar_propuesta", {"id": pid, "estado": "rechazada", "nota": "x"})
    assert is_err and "ya esta procesada" in again
    assert call(client, CLAUDE, "listar_propuestas", {})[1]["total"] == 0
    assert call(client, MUSE, "mis_propuestas", {"estado": "procesada"})[1]["total"] == 1


def test_idempotency_and_conflict(client):
    first = call(client, MUSE, "proponer_venta", VENTA)[1]
    again = call(client, MUSE, "proponer_venta", VENTA)[1]
    assert again["duplicada"] is True and again["id"] == first["id"]
    changed = {**VENTA, "cliente": "Otra"}
    is_err, msg = call(client, MUSE, "proponer_venta", changed)
    assert is_err and "idempotency_key" in msg


def test_payment_reference_is_unique_until_rejected(client):
    abono = {"idempotency_key": "abono-0001-aaaa", "cliente": "Andrea", "monto": 25, "moneda": "usdt", "referencia": "ORD-9"}
    first = call(client, MUSE, "proponer_abono", abono)[1]
    is_err, msg = call(client, MUSE, "proponer_abono", {**abono, "idempotency_key": "abono-0002-bbbb"})
    assert is_err and "ya fue propuesta" in msg
    # una venta con la misma referencia tampoco se acepta
    is_err, msg = call(client, MUSE, "proponer_venta", {**VENTA, "abono": {"monto": 25, "moneda": "usdt", "referencia": "ord-9"}})
    assert is_err and "ya fue propuesta" in msg
    call(client, CLAUDE, "marcar_propuesta", {"id": first["id"], "estado": "rechazada", "nota": "mal leido"})
    is_err, _ = call(client, MUSE, "proponer_abono", {**abono, "idempotency_key": "abono-0003-cccc"})
    assert not is_err


def test_strict_validation(client):
    for bad in (
        {**VENTA, "extra": 1},
        {**VENTA, "items": []},
        {**VENTA, "cliente": ""},
        {**VENTA, "idempotency_key": "corta"},
        {**VENTA, "abono": {"monto": -5, "moneda": "usd"}},
        {**VENTA, "abono": {"monto": 5, "moneda": "btc"}},
        {**VENTA, "items": [{"id_prenda": "1", "seguridad": "altisima"}]},
        {**VENTA, "notas": "x" * 501},
    ):
        is_err, msg = call(client, MUSE, "proponer_venta", bad)
        assert is_err and "invalidos" in msg


def test_claude_token_cannot_use_muse_listing(client):
    call(client, MUSE, "proponer_venta", VENTA)
    assert call(client, CLAUDE, "mis_propuestas", {})[0] is True


def test_body_limit_and_bad_json(client):
    headers = {"Authorization": f"Bearer {MUSE}", "Content-Type": "application/json"}
    assert client.post("/mcp", content=b"{no es json", headers=headers).status_code == 400
    big = b'{"jsonrpc":"2.0","id":1,"method":"ping","params":{"x":"' + b"a" * 70000 + b'"}}'
    assert client.post("/mcp", content=big, headers=headers).status_code == 413


def test_rate_limit(client):
    headers = {"Authorization": f"Bearer {MUSE}"}
    codes = [client.post("/mcp", json={"jsonrpc": "2.0", "id": i, "method": "ping"}, headers=headers).status_code for i in range(65)]
    assert codes[:60] == [200] * 60 and codes[-1] == 429


def test_health_is_public(client):
    assert client.get("/health").json() == {"status": "ok"}


def test_unknown_method(client):
    assert rpc(client, MUSE, "resources/list")["error"]["code"] == -32601
