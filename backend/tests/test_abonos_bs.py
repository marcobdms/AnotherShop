import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app import crm_router
from app.admin_auth import verify_admin


@pytest.fixture
def client(monkeypatch):
    capturado = {}
    monkeypatch.setattr(
        crm_router.repository, "create_payment",
        lambda cid, fields: capturado.update(fields) or {"id": "x", **fields},
    )
    app = FastAPI()
    app.include_router(crm_router.router)
    app.dependency_overrides[verify_admin] = lambda: "admin"
    return TestClient(app), capturado


def test_abono_en_bs_calcula_el_equivalente_con_la_tasa(client):
    http, capturado = client
    r = http.post("/crm/clientes/c1/abonos", json={"monto": 20108, "metodo": "pago_movil", "moneda": "bs", "tasa": 1005.04})
    assert r.status_code == 201
    assert capturado["monto_usd"] == 20.01


def test_abono_en_eur_usa_la_tasa_como_usd_por_euro(client):
    http, capturado = client
    http.post("/crm/clientes/c1/abonos", json={"monto": 10, "metodo": "efectivo", "moneda": "eur", "tasa": 1.07})
    assert capturado["monto_usd"] == 10.7


def test_monto_usd_explicito_manda_sobre_la_tasa(client):
    http, capturado = client
    http.post("/crm/clientes/c1/abonos", json={"monto": 10097.11, "metodo": "pago_movil", "moneda": "bs", "tasa": 1005.04, "monto_usd": 10})
    assert capturado["monto_usd"] == 10


def test_abono_en_usd_no_se_toca(client):
    http, capturado = client
    http.post("/crm/clientes/c1/abonos", json={"monto": 15, "metodo": "efectivo"})
    assert capturado["monto_usd"] is None and capturado["tasa"] is None
