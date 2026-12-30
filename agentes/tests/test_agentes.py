import os
import sys

os.environ["AGENTES_TESTING"] = "1"
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from fastapi import FastAPI
from fastapi.testclient import TestClient

from main import crear


def test_reparte_por_ruta():
    puente, pasarela = FastAPI(), FastAPI()

    @puente.get("/health")
    def h():
        return {"quien": "puente"}

    @puente.get("/v10")  # no empieza por /v1/
    def v10():
        return {"quien": "puente"}

    @pasarela.get("/v1/x")
    def x():
        return {"quien": "pasarela"}

    c = TestClient(crear(puente, pasarela))
    assert c.get("/health").json() == {"quien": "puente"}
    assert c.get("/v10").json() == {"quien": "puente"}
    assert c.get("/v1/x").json() == {"quien": "pasarela"}


def test_rutas_del_bot():
    puente, pasarela, bot = FastAPI(), FastAPI(), FastAPI()

    for ruta in ("/panel", "/admin/x", "/wa/webhook"):
        bot.add_api_route(ruta, lambda: {"quien": "bot"})
    puente.add_api_route("/health", lambda: {"quien": "puente"})

    c = TestClient(crear(puente, pasarela, bot))
    for ruta in ("/panel", "/admin/x", "/wa/webhook"):
        assert c.get(ruta).json() == {"quien": "bot"}
    assert c.get("/health").json() == {"quien": "puente"}
    assert TestClient(crear(puente, pasarela)).get("/panel").status_code == 404
