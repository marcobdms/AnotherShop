import io

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from PIL import Image

from app import instagram
from app.admin_auth import verify_admin

BASE = "https://api.test"


def _producto(pid, disponible=True, stock=None, imagenes=("https://img/a.jpg",), **extra):
    data = {
        "id": pid, "ref": f"R{pid}", "nombre": "VESTIDO TIRANTES PUNTO", "precio": 18.0,
        "tallas": ["XS", "S", "M", "L", "XL"], "disponible": disponible,
        "variante_color": "Azul", "variante_tallas": stock if stock is not None else {"M": 1, "S": 2, "XL": 0},
        "imagen": imagenes[0] if imagenes else "", "imagenes": list(imagenes),
    }
    data.update(extra)
    return data


@pytest.fixture
def catalogo(monkeypatch):
    productos = [
        _producto("1"),
        _producto("2", imagenes=("https://img/a.jpg", "https://img/b.jpg")),
        _producto("3", disponible=False),
        _producto("4", stock={}),
        _producto("5", imagenes=()),
    ]
    # load_catalog() real no trae stock: el inventario va aparte, como en produccion.
    crudos = [{k: v for k, v in p.items() if k not in ("variante_tallas", "variante_color")} for p in productos]
    inventario = {
        p["id"]: {"variantes": [{"color": p["variante_color"], "hex": "#000", "tallas": p["variante_tallas"]}]}
        for p in productos if p["variante_tallas"]
    }
    monkeypatch.setattr(instagram.repository, "load_catalog", lambda: {"productos": crudos})
    monkeypatch.setattr(instagram.repository, "load_inventory", lambda: inventario)
    monkeypatch.setattr(instagram, "_already_published", lambda: {"2": {"media_id": "m", "permalink": "p"}})
    monkeypatch.setenv("SITE_URL", "https://tienda.test")
    monkeypatch.delenv("INSTAGRAM_HASHTAGS", raising=False)
    return productos


def test_caption_incluye_precio_tallas_con_stock_y_sin_cantidades(catalogo):
    caption = instagram.build_caption(catalogo[0], instagram._tallas_con_stock(catalogo[0]))
    assert "Vestido tirantes punto" in caption
    assert "$18 USD" in caption
    assert "Tallas: S · M" in caption  # XL tiene 0 y se omite; orden de tallas
    assert "tienda.test" in caption
    assert "1" not in caption.split("Tallas:")[1].split("\n")[0]  # sin cantidades


def test_borradores_y_omitidos(catalogo):
    data = instagram.build_drafts(BASE)
    ids = {d["producto_id"]: d for d in data["borradores"]}
    assert set(ids) == {"1", "2"}
    assert ids["1"]["miniatura"] == "https://img/a.jpg"
    assert ids["1"]["tipo"] == "IMAGE" and ids["2"]["tipo"] == "CAROUSEL"
    assert ids["2"]["publicado"] is True and ids["1"]["publicado"] is False
    assert ids["2"]["imagenes"] == [f"{BASE}/instagram/img/2/0.jpg", f"{BASE}/instagram/img/2/1.jpg"]
    motivos = {o["id"]: o["motivo"] for o in data["omitidos"]}
    assert motivos == {"3": "agotado", "4": "sin stock registrado", "5": "sin imagen"}


@pytest.mark.parametrize("size", [(723, 965), (1000, 1000), (2000, 400), (300, 900)])
def test_jpeg_cumple_relacion_de_aspecto(size):
    buf = io.BytesIO()
    Image.new("RGB", size, (200, 210, 220)).save(buf, "WEBP")
    out = Image.open(io.BytesIO(instagram._jpeg_4x5(buf.getvalue())))
    assert out.format == "JPEG" and out.mode == "RGB"
    assert 0.8 - 0.01 <= out.width / out.height <= 1.91 + 0.01


@pytest.fixture
def client(catalogo):
    app = FastAPI()
    app.include_router(instagram.router)
    app.dependency_overrides[verify_admin] = lambda: "admin"
    return TestClient(app)


def test_publicar_es_prueba_en_seco_por_defecto(client, monkeypatch):
    monkeypatch.setattr(instagram, "publish_draft", lambda *a: pytest.fail("no debe publicar"))
    r = client.post("/instagram/publish", json={"producto_id": "1"})
    assert r.status_code == 200 and r.json()["dry_run"] is True


def test_no_republica_ni_publica_no_elegibles(client, monkeypatch):
    monkeypatch.setattr(instagram, "refresh_token_if_needed", lambda: None)
    monkeypatch.setattr(instagram, "publish_draft", lambda *a: pytest.fail("no debe publicar"))
    assert client.post("/instagram/publish", json={"producto_id": "2", "dry_run": False}).status_code == 409
    assert client.post("/instagram/publish", json={"producto_id": "3", "dry_run": False}).status_code == 404


def test_lote_se_detiene_al_primer_fallo(client, monkeypatch):
    llamadas = []

    def falso(draft, usuario):
        llamadas.append(draft["producto_id"])
        raise instagram.InstagramError("limite")

    monkeypatch.setattr(instagram, "refresh_token_if_needed", lambda: None)
    monkeypatch.setattr(instagram, "publish_draft", falso)
    r = client.post("/instagram/publish-batch", json={"cantidad": 3, "dry_run": False})
    assert r.status_code == 200 and len(llamadas) == 1 and r.json()["fallos"][0]["error"] == "limite"


def test_imagenes_publicas_y_resto_protegido(catalogo):
    app = FastAPI()
    app.include_router(instagram.router)
    c = TestClient(app)
    assert c.get("/instagram/drafts").status_code == 401
    assert c.post("/instagram/publish", json={"producto_id": "1", "dry_run": False}).status_code == 401
    assert c.get("/instagram/status").status_code == 401


def test_colores_y_tallas_se_suman_entre_variantes(monkeypatch):
    prod = {"id": "9", "ref": "R9", "nombre": "CAMISA", "precio": 20, "tallas": ["S", "M"], "disponible": True,
            "imagen": "u", "imagenes": ["u"]}
    inv = {"9": {"variantes": [
        {"color": "Azul", "tallas": {"S": 1, "M": 0}},
        {"color": "Negro", "tallas": {"S": 2, "M": 3}},
    ]}}
    monkeypatch.setattr(instagram.repository, "load_catalog", lambda: {"productos": [prod]})
    monkeypatch.setattr(instagram.repository, "load_inventory", lambda: inv)
    (merged,) = instagram._catalog_products()
    assert merged["variante_tallas"] == {"S": 3, "M": 3}
    assert merged["variante_color"] == "Azul / Negro"


def test_host_segun_tipo_de_token(monkeypatch):
    monkeypatch.delenv("INSTAGRAM_GRAPH_HOST", raising=False)
    assert instagram._host("EAAB123") == "https://graph.facebook.com"
    assert instagram._host("IGAA123") == "https://graph.instagram.com"
    monkeypatch.setenv("INSTAGRAM_GRAPH_HOST", "https://x.test/")
    assert instagram._host("EAAB123") == "https://x.test"


def test_publish_registra_intentos_buenos_y_malos(monkeypatch):
    registro = []
    monkeypatch.setattr(instagram, "_log_attempt", lambda d, u, ok, det: registro.append((d["producto_id"], ok, det)))
    draft = {"producto_id": "7", "nombre": "X", "tipo": "IMAGE"}

    monkeypatch.setattr(instagram, "_publish", lambda d, u: {"producto_id": "7", "media_id": "m1", "permalink": "https://ig/p/1"})
    instagram.publish_draft(draft, "ana")

    def falla(d, u):
        raise instagram.InstagramError("Invalid OAuth access token")

    monkeypatch.setattr(instagram, "_publish", falla)
    with pytest.raises(instagram.InstagramError):
        instagram.publish_draft(draft, "ana")

    assert registro[0][:2] == ("7", True) and registro[0][2]["permalink"] == "https://ig/p/1"
    assert registro[1][:2] == ("7", False) and "OAuth" in registro[1][2]["error"]
