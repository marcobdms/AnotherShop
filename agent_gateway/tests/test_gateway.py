import hashlib
import os
import sys

os.environ["GATEWAY_TESTING"] = "1"
HERE = os.path.dirname(__file__)
sys.path.insert(0, os.path.join(HERE, ".."))
sys.path.insert(0, os.path.join(HERE, "..", "..", "backend"))

import pytest
from fastapi.testclient import TestClient

from gateway import LectorPuente, create_app

TOKEN = "t" * 40
H = {"Authorization": f"Bearer {TOKEN}"}
PID = "a" * 32
CID = "11111111-1111-1111-1111-111111111111"
VID = "22222222-2222-2222-2222-222222222222"


@pytest.fixture()
def client():
    return TestClient(create_app(TOKEN))


def test_token_must_be_strong():
    with pytest.raises(RuntimeError):
        create_app("corto")


def test_health_is_public_and_everything_else_needs_token(client):
    assert client.get("/health").json() == {"status": "ok"}
    for path in ("/v1/prendas/1", "/v1/clientes?q=ana", "/v1/referencias?ref=abcd"):
        assert client.get(path).status_code == 401
        assert client.get(path, headers={"Authorization": "Bearer " + "x" * 40}).status_code == 401
    assert client.post("/v1/ventas", json={}).status_code == 401


def test_rate_limit(client):
    codes = [client.get("/v1/clientes?q=a", headers=H).status_code for _ in range(125)]
    assert 429 in codes


def test_proposal_id_must_be_32_hex(client):
    r = client.get("/v1/propuestas/no-valido/registro", headers=H)
    assert r.status_code == 422 and r.json()["detail"]["codigo"] == "proposal_id_invalido"


def test_search_needs_two_letters(client):
    r = client.get("/v1/clientes?q=a", headers=H)
    assert r.status_code == 422


def test_reference_too_short(client):
    assert client.get("/v1/referencias?ref=ab", headers=H).status_code == 422


def test_strict_models(client):
    body = {"proposal_id": PID, "cliente_id": CID, "items": [{"producto_id": "1", "variante_id": VID, "talla": "M", "precio_unitario": 10, "x": 1}]}
    assert client.post("/v1/ventas", json=body, headers=H).status_code == 422
    body["items"][0].pop("x")
    body["extra"] = True
    assert client.post("/v1/ventas", json=body, headers=H).status_code == 422


def test_item_limits(client):
    item = {"producto_id": "1", "variante_id": VID, "talla": "M", "cantidad": 6, "precio_unitario": 10}
    r = client.post("/v1/ventas", json={"proposal_id": PID, "cliente_id": CID, "items": [item]}, headers=H)
    assert r.status_code == 422


def test_payment_in_bs_needs_rate_and_is_range_checked(client):
    base = {"proposal_id": PID, "cliente_id": CID, "monto": 1000, "moneda": "bs"}
    r = client.post("/v1/abonos", json=base, headers=H)
    assert r.status_code == 422 and r.json()["detail"]["codigo"] == "falta_tasa"
    r = client.post("/v1/abonos", json={**base, "monto": 10_000_000, "tasa": 100}, headers=H)
    assert r.status_code == 422 and r.json()["detail"]["codigo"] == "monto_fuera_de_rango"


def test_body_too_big(client):
    r = client.post("/v1/ventas", content=b"x" * 40000, headers={**H, "Content-Type": "application/json"})
    assert r.status_code == 413


READ = "r" * 40
PUBLISHED = hashlib.sha256(READ.encode()).hexdigest()


def test_bridge_key_only_reaches_reports():
    c = TestClient(create_app(TOKEN, LectorPuente("https://puente", lambda url: PUBLISHED)))
    h = {"Authorization": f"Bearer {READ}"}
    for path in ("/v1/prendas/1", "/v1/clientes?q=ana", "/v1/referencias?ref=abcd", f"/v1/propuestas/{PID}/registro"):
        assert c.get(path, headers=h).status_code == 401
    for path in ("/v1/clientes", "/v1/ventas", "/v1/abonos", "/v1/reportes/resumen"):
        assert c.post(path, json={}, headers=h).status_code == 401
    # llega a la validacion del informe (422), es decir, paso el control de acceso
    assert c.get("/v1/reportes/resumen?periodo=siglo", headers=h).status_code == 422
    other = {"Authorization": "Bearer " + "x" * 40}
    assert c.get("/v1/reportes/resumen?periodo=siglo", headers=other).status_code == 401


def test_bridge_key_is_cached_rotates_and_expires(monkeypatch):
    now, published, calls = [1000.0], [PUBLISHED], []
    monkeypatch.setattr("gateway.time.monotonic", lambda: now[0])

    def descargar(url):
        calls.append(url)
        if not published[0]:
            raise OSError("puente caido")
        return published[0]

    lector = LectorPuente("https://puente/", descargar)
    assert lector.valida(READ.encode()) and lector.valida(READ.encode())
    assert calls == ["https://puente/huella-lectura"]
    assert not lector.valida(b"mala") and len(calls) == 1  # no se le puede forzar a llamar sin parar
    published[0] = ""
    now[0] += lector.TTL + 1
    assert not lector.valida(READ.encode())  # sin huella reciente no se acepta nada
    published[0] = hashlib.sha256(b"nueva").hexdigest()
    now[0] += lector.REINTENTO
    assert lector.valida(b"nueva") and not lector.valida(READ.encode())
    with pytest.raises(RuntimeError):
        LectorPuente("http://puente")


def test_period_ranges():
    from datetime import datetime

    from reportes import rango

    ahora = datetime(2026, 3, 10, 15, 30)
    assert rango("hoy", ahora) == (datetime(2026, 3, 10), datetime(2026, 3, 11))
    assert rango("ayer", ahora) == (datetime(2026, 3, 9), datetime(2026, 3, 10))
    assert rango("7d", ahora) == (datetime(2026, 3, 4), datetime(2026, 3, 11))
    assert rango("mes_anterior", ahora) == (datetime(2026, 2, 1), datetime(2026, 3, 1))
