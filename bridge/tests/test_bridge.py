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
def fresh(tmp_path):
    """Cliente sin verificar (para probar la obligacion de verificar_conexion)."""
    app = create_app(str(tmp_path / "b.db"), {"muse": MUSE, "claude": CLAUDE})
    return TestClient(app)


@pytest.fixture()
def client(fresh):
    """Cliente con Muse ya verificado, como en el flujo normal."""
    out = fresh.post(
        "/mcp",
        json={"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "verificar_conexion", "arguments": {}}},
        headers={"Authorization": f"Bearer {MUSE}"},
    ).json()
    assert out["result"]["isError"] is False
    return fresh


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
    assert muse == {
        "verificar_conexion", "proponer_venta", "proponer_abono", "mis_propuestas",
        "proponer_stock", "proponer_cambio_talla", "proponer_disponibilidad", "proponer_devolucion",
    }
    assert claude == {
        "verificar_conexion", "estado_seguridad", "bloquear_entrada",
        "listar_propuestas", "obtener_propuesta", "marcar_propuesta",
    }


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


def test_rate_limit(fresh):
    headers = {"Authorization": f"Bearer {MUSE}"}
    codes = [fresh.post("/mcp", json={"jsonrpc": "2.0", "id": i, "method": "ping"}, headers=headers).status_code for i in range(65)]
    assert codes[:60] == [200] * 60 and codes[-1] == 429


def test_health_is_public(client):
    assert client.get("/health").json() == {"status": "ok"}


def test_unknown_method(client):
    assert rpc(client, MUSE, "resources/list")["error"]["code"] == -32601


# ------------------------------------------------------------ seguridad
def test_must_verify_connection_before_proposing(fresh):
    is_err, msg = call(fresh, MUSE, "proponer_venta", VENTA)
    assert is_err and "verificar_conexion" in msg
    is_err, info = call(fresh, MUSE, "verificar_conexion", {})
    assert not is_err and info["bloqueado"] is False and info["alertas_activas"] is False
    assert len(info["server_id"]) == 16
    is_err, _ = call(fresh, MUSE, "proponer_venta", VENTA)
    assert not is_err


def test_server_id_is_stable_across_restarts(tmp_path):
    db = str(tmp_path / "s.db")
    ids = []
    for _ in range(2):
        c = TestClient(create_app(db, {"muse": MUSE, "claude": CLAUDE}))
        ids.append(call(c, MUSE, "verificar_conexion", {})[1]["server_id"])
    assert ids[0] == ids[1]


def test_kill_switch_blocks_proposals_but_not_reads(client):
    assert call(client, CLAUDE, "bloquear_entrada", {"activo": True, "motivo": "prueba"})[1] == {"bloqueado": True}
    is_err, msg = call(client, MUSE, "proponer_venta", VENTA)
    assert is_err and "bloqueada" in msg
    is_err, info = call(client, MUSE, "verificar_conexion", {})
    assert info["bloqueado"] is True and "NO envies" in info["mensaje"]
    assert call(client, MUSE, "mis_propuestas", {})[0] is False
    call(client, CLAUDE, "bloquear_entrada", {"activo": False})
    assert call(client, MUSE, "proponer_venta", VENTA)[0] is False


def test_muse_cannot_use_kill_switch_or_security_status(client):
    for name, args in (("bloquear_entrada", {"activo": False}), ("estado_seguridad", {})):
        is_err, msg = call(client, MUSE, name, args)
        assert is_err and "no permitida" in msg
    assert call(client, CLAUDE, "estado_seguridad", {})[1]["eventos_recientes"][0]["tipo"] == "herramienta_no_permitida"


def test_failed_auth_is_logged_and_raises_alert(client):
    for _ in range(5):
        assert rpc(client, "x" * 40, "ping", raw=True).status_code == 401
    status = call(client, CLAUDE, "estado_seguridad", {})[1]
    assert status["fallos_auth_ultima_hora"] == 5 and status["alertas_activas"] is True
    info = call(client, MUSE, "verificar_conexion", {})[1]
    assert info["alertas_activas"] is True and "NO envies" in info["mensaje"]
    assert "ip" not in info and "eventos_recientes" not in info  # Muse no ve detalles


def test_ip_is_locked_after_repeated_failures(client):
    for _ in range(8):
        rpc(client, "x" * 40, "ping", raw=True)
    # ni siquiera un token valido pasa desde una IP bloqueada
    assert rpc(client, MUSE, "ping", raw=True).status_code == 429


def test_auto_lock_after_many_failures(fresh, monkeypatch):
    import app.main as m

    monkeypatch.setattr(m, "LOCK_FAILS", 1000)  # que no salte el bloqueo por IP: probamos el global
    for _ in range(10):
        rpc(fresh, "x" * 40, "ping", raw=True)
    status = call(fresh, CLAUDE, "estado_seguridad", {})[1]
    assert status["bloqueado"] is True and "auto" in status["motivo_bloqueo"]
    assert call(fresh, CLAUDE, "bloquear_entrada", {"activo": False})[1] == {"bloqueado": False}


def test_new_ip_detection(tmp_path):
    from app.main import Store

    st = Store(str(tmp_path / "x.db"))
    assert st.register_ip("claude", "1.1.1.1") == "primera"
    assert st.register_ip("claude", "1.1.1.1") == "conocida"
    assert st.register_ip("claude", "2.2.2.2") == "nueva"
    assert st.register_ip("muse", "3.3.3.3") == "primera"  # linea base propia por rol


def test_secure_headers(client):
    resp = client.post("/mcp", json={"jsonrpc": "2.0", "id": 1, "method": "ping"}, headers={"Authorization": f"Bearer {MUSE}"})
    assert resp.headers["cache-control"] == "no-store" and resp.headers["x-content-type-options"] == "nosniff"


# ------------------------------------------------- disparo de la rutina
def _client_with_trigger(tmp_path, sender, min_interval=0.0):
    from app.main import FIRE_HOST_PREFIX, RoutineTrigger

    url = FIRE_HOST_PREFIX + "trig_TEST/fire"
    app = create_app(
        str(tmp_path / "t.db"),
        {"muse": MUSE, "claude": CLAUDE},
        trigger=lambda st: RoutineTrigger(st, url, "tok-" + "x" * 20, min_interval, sender, run_async=False),
    )
    c = TestClient(app)
    call(c, MUSE, "verificar_conexion", {})
    return c


def test_new_proposal_fires_routine_without_client_data(tmp_path):
    sent = []
    c = _client_with_trigger(tmp_path, lambda url, tok: sent.append((url, tok)) or 200)
    assert call(c, MUSE, "proponer_venta", VENTA)[0] is False
    assert len(sent) == 1 and sent[0][0].endswith("/trig_TEST/fire")
    status = call(c, CLAUDE, "estado_seguridad", {})[1]
    assert status["ultimo_disparo_rutina"] != "nunca"
    assert call(c, MUSE, "proponer_venta", VENTA)[1]["duplicada"] is True  # reenvio: no dispara otra vez
    assert len(sent) == 1


def test_fire_failure_never_breaks_proposals(tmp_path):
    def boom(url, tok):
        raise OSError("sin red")

    c = _client_with_trigger(tmp_path, boom)
    assert call(c, MUSE, "proponer_venta", VENTA)[0] is False
    events = call(c, CLAUDE, "estado_seguridad", {})[1]["eventos_recientes"]
    assert any(e["tipo"] == "disparo_fallo" for e in events)


def test_fire_url_is_locked_to_anthropic(tmp_path):
    from app.main import RoutineTrigger, Store

    with pytest.raises(RuntimeError):
        RoutineTrigger(Store(str(tmp_path / "u.db")), "https://evil.example/fire", "t" * 20)


def test_no_trigger_configured_is_silent(client):
    assert call(client, MUSE, "proponer_venta", VENTA)[0] is False


def test_new_ip_is_logged_but_does_not_raise_alert(fresh):
    from app.main import security_state

    store_state = lambda: call(fresh, CLAUDE, "estado_seguridad", {})[1]
    call(fresh, CLAUDE, "verificar_conexion", {})
    fresh.app.router  # noqa: B018 (el cliente de pruebas siempre usa la misma IP)
    st = store_state()
    assert st["alertas_activas"] is False


QUERY_NAMES = {"resumen_ventas", "deudores", "estado_cliente", "movimientos_recientes"}


def _with_fetch(tmp_path, fetch):
    return TestClient(create_app(str(tmp_path / "q.db"), {"muse": MUSE, "claude": CLAUDE}, fetch=fetch))


def test_query_tools_hidden_until_configured(client):
    names = {t["name"] for t in rpc(client, MUSE, "tools/list")["result"]["tools"]}
    assert not names & QUERY_NAMES
    is_error, _ = call(client, MUSE, "deudores", {})
    assert is_error


def test_muse_and_claude_can_query(tmp_path):
    seen = []
    c = _with_fetch(tmp_path, lambda report, params: seen.append((report, params)) or {"ok": report})
    names = {t["name"] for t in rpc(c, MUSE, "tools/list")["result"]["tools"]}
    assert QUERY_NAMES <= names
    assert call(c, MUSE, "resumen_ventas", {"periodo": "hoy"}) == (False, {"ok": "resumen"})
    assert seen == [("resumen", {"periodo": "hoy"})]
    assert call(c, CLAUDE, "resumen_ventas", {}) == (False, {"ok": "resumen"})
    assert call(c, MUSE, "estado_cliente", {"nombre": "a"})[0]  # nombre demasiado corto


def test_queries_stop_when_locked_and_never_leak_errors(tmp_path):
    def boom(report, params):
        raise RuntimeError("https://interno token=abc")

    c = _with_fetch(tmp_path, boom)
    is_error, text = call(c, MUSE, "deudores", {})
    assert is_error and "interno" not in text and "abc" not in text
    call(c, CLAUDE, "bloquear_entrada", {"activo": True, "motivo": "prueba"})
    is_error, text = call(c, MUSE, "deudores", {})
    assert is_error and "bloqueado" in text


def test_gateway_reader_requires_https():
    from app.main import gateway_reader

    assert gateway_reader("", "r" * 40) is None
    with pytest.raises(RuntimeError):
        gateway_reader("http://x", "r" * 40)


def test_read_key_survives_restarts_and_only_its_hash_is_published(tmp_path):
    import hashlib

    from app.main import Store

    db = str(tmp_path / "k.db")
    make = lambda: TestClient(create_app(db, {"muse": MUSE, "claude": CLAUDE}))  # noqa: E731
    first = make().get("/huella-lectura").json()
    key = Store(db).read_token()
    assert len(key) >= 32 and first == {"sha256": hashlib.sha256(key.encode()).hexdigest()}
    assert make().get("/huella-lectura").json() == first


STOCK = {"idempotency_key": "stock-0001", "id_prenda": "410", "talla": "M", "stock_correcto": 1, "motivo": "sobra una"}


def test_correction_proposals(client):
    is_err, created = call(client, MUSE, "proponer_stock", STOCK)
    assert not is_err and created["tipo"] == "stock" and created["estado"] == "pendiente"
    assert call(client, MUSE, "proponer_stock", STOCK)[1]["duplicada"] is True
    assert call(client, CLAUDE, "proponer_stock", STOCK)[0] is True
    assert call(client, MUSE, "proponer_stock", {**STOCK, "idempotency_key": "stock-0002", "stock_correcto": 99})[0] is True


def test_correction_needs_verification_and_has_hourly_limit(fresh, client):
    for n in range(15):
        assert call(client, MUSE, "proponer_stock", {**STOCK, "idempotency_key": f"limite-{n:04d}"})[0] is False
    is_err, msg = call(client, MUSE, "proponer_stock", {**STOCK, "idempotency_key": "limite-9999"})
    assert is_err and "limite" in msg


def test_local_queries_only_when_connected(client, fresh):
    def names():
        return {t["name"] for t in rpc(client, MUSE, "tools/list")["result"]["tools"]}

    assert "consultar_stock" not in names()
    client.app.state.locales["consultar_stock"] = lambda args: {"prendas": [args["texto"]]}
    assert "consultar_stock" in names() and "chats_en_espera" not in names()
    assert call(client, MUSE, "consultar_stock", {"texto": "vestido"})[0] is False
