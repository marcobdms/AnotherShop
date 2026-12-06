import time

import pytest
from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient

from app import admin_auth

SECRET = "x" * 64


@pytest.fixture(autouse=True)
def entorno(monkeypatch):
    monkeypatch.setenv("ADMIN_JWT_SECRET", SECRET)
    monkeypatch.setenv("ADMIN_TOKEN", "token-viejo-12")
    monkeypatch.delenv("ALLOW_LEGACY_ADMIN_TOKEN", raising=False)
    monkeypatch.delenv("ADMIN_SESSION_HOURS", raising=False)
    admin_auth._FAILS.clear()


@pytest.fixture
def tabla(monkeypatch):
    """admin_users en memoria: una con hash, otra aun en texto plano."""
    rows = [
        {"username": "ana", "password": "migrado:abc", "password_hash": admin_auth._hash("clave-de-ana-1")},
        {"username": "beto", "password": "clave-beto", "password_hash": None},
    ]
    monkeypatch.setattr(admin_auth, "_load_admins", lambda: [dict(r) for r in rows])

    def upgrade(username, old_plain, new_hash):
        for row in rows:
            if row["username"] == username and row["password"] == old_plain:
                row["password_hash"] = new_hash
                row["password"] = "migrado:" + "0" * 32

    def set_hash(username, new_hash):
        for row in rows:
            if row["username"] == username:
                row["password_hash"] = new_hash
                return True
        return False

    monkeypatch.setattr(admin_auth, "_upgrade_plaintext", upgrade)
    monkeypatch.setattr(admin_auth, "_set_hash", set_hash)
    return rows


@pytest.fixture
def client(tabla):
    app = FastAPI()
    app.include_router(admin_auth.router)

    @app.get("/protegida")
    def protegida(usuario: str = Depends(admin_auth.verify_admin)):
        return {"usuario": usuario}

    return TestClient(app)


# ── token ──────────────────────────────────────────────────────────────────────


def test_token_ida_y_vuelta():
    token, expires = admin_auth.issue_token("ana")
    assert admin_auth.read_token(token) == "ana"
    assert expires > time.time()


def test_token_caducado():
    token, _ = admin_auth.issue_token("ana", now=time.time() - 13 * 3600)
    assert admin_auth.read_token(token) is None


def test_token_manipulado_o_de_otra_clave(monkeypatch):
    token, _ = admin_auth.issue_token("ana")
    header, payload, signature = token.split(".")
    assert admin_auth.read_token(f"{header}.{payload}.{signature[:-2]}aa") is None
    monkeypatch.setenv("ADMIN_JWT_SECRET", "y" * 64)
    assert admin_auth.read_token(token) is None


def test_jwt_de_cliente_supabase_no_vale_como_admin():
    falso = "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJzdWIiOiJ1c3VhcmlvIiwiYXVkIjoiYXV0aGVudGljYXRlZCJ9.firma"
    assert admin_auth.read_token(falso) is None


def test_sin_secreto_no_se_emiten_ni_aceptan_sesiones(monkeypatch):
    monkeypatch.delenv("ADMIN_JWT_SECRET")
    with pytest.raises(Exception) as error:
        admin_auth.issue_token("ana")
    assert getattr(error.value, "status_code", None) == 503
    assert admin_auth.read_token("a.b.c") is None


# ── autenticacion ──────────────────────────────────────────────────────────────


def test_login_con_hash(tabla):
    assert admin_auth.authenticate("clave-de-ana-1") == "ana"
    assert admin_auth.authenticate("clave-de-ana-1", "beto") is None
    assert admin_auth.authenticate("otra") is None


def test_login_en_claro_migra_y_destruye_el_texto_plano(tabla):
    assert admin_auth.authenticate("clave-beto") == "beto"
    beto = next(r for r in tabla if r["username"] == "beto")
    assert beto["password_hash"] and beto["password"].startswith("migrado:")
    assert admin_auth.authenticate("clave-beto") == "beto"  # ya por bcrypt
    assert admin_auth.authenticate("migrado:" + "0" * 32) is None  # el marcador no es una clave


def test_no_acepta_contrasenas_vacias_ni_gigantes(tabla):
    assert admin_auth.authenticate("") is None
    assert admin_auth.authenticate("a" * 500) is None


# ── rutas ──────────────────────────────────────────────────────────────────────


def test_login_ok_y_acceso_a_ruta_protegida(client):
    res = client.post("/admin-auth/login", json={"password": "clave-de-ana-1"})
    assert res.status_code == 200
    body = res.json()
    assert body["usuario"] == "ana"
    ok = client.get("/protegida", headers={"Authorization": f"Bearer {body['token']}"})
    assert ok.status_code == 200 and ok.json() == {"usuario": "ana"}
    assert client.get("/admin-auth/me", headers={"Authorization": f"Bearer {body['token']}"}).json() == {"usuario": "ana"}


def test_login_incorrecto_da_401(client):
    assert client.post("/admin-auth/login", json={"password": "mal"}).status_code == 401


def test_freno_a_la_fuerza_bruta(client):
    for _ in range(8):
        assert client.post("/admin-auth/login", json={"password": "mal"}).status_code == 401
    bloqueado = client.post("/admin-auth/login", json={"password": "clave-de-ana-1"})
    assert bloqueado.status_code == 429 and "Retry-After" in bloqueado.headers


def test_cambiar_contrasena(client):
    token = client.post("/admin-auth/login", json={"password": "clave-de-ana-1"}).json()["token"]
    auth = {"Authorization": f"Bearer {token}"}
    assert client.post("/admin-auth/password", headers=auth, json={"actual": "mal", "nueva": "nueva-clave-123"}).status_code == 401
    assert client.post("/admin-auth/password", headers=auth, json={"actual": "clave-de-ana-1", "nueva": "corta"}).status_code == 422
    assert client.post("/admin-auth/password", headers=auth, json={"actual": "clave-de-ana-1", "nueva": "nueva-clave-123"}).status_code == 200
    assert client.post("/admin-auth/login", json={"password": "clave-de-ana-1"}).status_code == 401
    assert client.post("/admin-auth/login", json={"password": "nueva-clave-123"}).status_code == 200


# ── dependencia verify_admin ───────────────────────────────────────────────────


def test_sin_credenciales_401_y_ya_no_422(client):
    assert client.get("/protegida").status_code == 401


def test_token_estatico_antiguo_solo_con_el_interruptor(client, monkeypatch):
    assert client.get("/protegida", headers={"X-Admin-Token": "token-viejo-12"}).json() == {"usuario": "admin"}
    assert client.get("/protegida", headers={"X-Admin-Token": "otro"}).status_code == 401
    monkeypatch.setenv("ALLOW_LEGACY_ADMIN_TOKEN", "false")
    assert client.get("/protegida", headers={"X-Admin-Token": "token-viejo-12"}).status_code == 401


def test_bearer_ajeno_con_token_antiguo_valido_sigue_funcionando(client):
    headers = {"Authorization": "Bearer token-de-cliente-supabase", "X-Admin-Token": "token-viejo-12"}
    assert client.get("/protegida", headers=headers).status_code == 200


def test_bearer_invalido_solo_da_401(client):
    assert client.get("/protegida", headers={"Authorization": "Bearer nada"}).status_code == 401
