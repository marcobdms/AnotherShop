"""Las tres correcciones, ejecutadas de verdad sobre una base SQLite en memoria."""
import os
import re
import sys

os.environ["GATEWAY_TESTING"] = "1"
HERE = os.path.dirname(__file__)
sys.path.insert(0, os.path.join(HERE, ".."))
sys.path.insert(0, os.path.join(HERE, "..", "..", "backend"))

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event, text
from sqlalchemy.pool import StaticPool

import gateway
from app.drops import drop_activo

TOKEN = "t" * 40
H = {"Authorization": f"Bearer {TOKEN}"}
PID = "a" * 32
VENTA = "1" * 36
BLANCO = "2" * 36
AZUL = "3" * 36


@pytest.fixture()
def db(monkeypatch):
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)

    @event.listens_for(engine, "connect")
    def preparar(dbapi, _):
        dbapi.create_function("hashtext", 1, lambda t: 1)
        dbapi.create_function("pg_advisory_xact_lock", 1, lambda t: None)
        dbapi.execute("attach database ':memory:' as public")
        dbapi.execute("attach database ':memory:' as crm")

    @event.listens_for(engine, "before_cursor_execute", retval=True)
    def a_sqlite(conn, cursor, sql, params, context, many):
        sql = re.sub(r"cast\(\? as uuid\)", "?", sql)
        sql = sql.replace("::text", "")
        return re.sub(r" for update( of \w+)?", "", sql), params

    with engine.begin() as c:
        for ddl in (
            "create table public.productos (id text, nombre text, disponible bool, drop_nombre text)",
            "create table public.variantes (id text, producto_id text, color text, color_hex text)",
            "create table public.inventario (variante_id text, talla text, stock int, disponible bool, actualizado_en text)",
            "create table crm.ventas (id text, estado text, drop_nombre text, nota text, total real, cliente_id text)",
            "create table crm.venta_items (id text, venta_id text, producto_id text, variante_id text, talla text, cantidad int, color text, color_hex text, subtotal real)",
            "create table crm.abono_asignaciones (venta_id text, monto real)",
            "create table crm.clientes_balance_drop (cliente_id text, drop_nombre text, total_comprado real, total_abonado real, deuda real)",
        ):
            c.execute(text(ddl))
        d = {"d": drop_activo()}
        c.execute(text("insert into public.productos values ('410','Camisa',1,:d), ('9','Vieja',1,'Drop 1')"), d)
        c.execute(text(f"insert into public.variantes values ('{BLANCO}','410','Blanco','#fff'), ('{AZUL}','410','Azul',null)"))
        c.execute(text(f"insert into public.inventario values ('{BLANCO}','M',2,1,null), ('{BLANCO}','L',0,0,null), ('{AZUL}','L',1,1,null)"))
        c.execute(text(f"insert into crm.ventas values ('{VENTA}','activa',:d,'puente:{'b' * 32}',20,'c1')"), d)
        c.execute(text(f"insert into crm.venta_items values ('i1','{VENTA}','410','{BLANCO}','M',1,'Blanco','#fff',20)"))
    monkeypatch.setattr(gateway, "get_engine", lambda: engine)
    return engine


@pytest.fixture()
def client(db):
    return TestClient(gateway.create_app(TOKEN))


def uno(db, sql):
    with db.connect() as c:
        return c.execute(text(sql)).scalar()


def stock(db, variante, talla):
    return uno(db, f"select stock from public.inventario where variante_id='{variante}' and talla='{talla}'")


def post(client, ruta, **body):
    r = client.post(f"/v1/correcciones/{ruta}", json={"proposal_id": PID, **body}, headers=H)
    return r.status_code, r.json()


def corregir(client, actual, nuevo, talla="M", producto="410"):
    return post(client, "stock", producto_id=producto, variante_id=BLANCO, talla=talla, stock_actual=actual, stock_nuevo=nuevo)


def test_stock_corrige_y_no_repite(client, db):
    assert corregir(client, 2, 1)[0] == 200
    assert stock(db, BLANCO, "M") == 1
    assert corregir(client, 2, 1)[1]["ya_aplicado"] is True


def test_stock_a_cero_marca_la_talla(client, db):
    assert corregir(client, 2, 0)[0] == 200
    assert uno(db, f"select disponible from public.inventario where variante_id='{BLANCO}' and talla='M'") == 0


def test_stock_limites(client, db):
    assert corregir(client, 1, 3)[1]["detail"]["codigo"] == "stock_cambiado"
    assert corregir(client, 2, 8)[1]["detail"]["codigo"] == "cambio_excesivo"
    assert corregir(client, 2, 21)[0] == 422
    assert corregir(client, 2, 1, talla="XL")[1]["detail"]["codigo"] == "talla_no_existe"
    assert corregir(client, 2, 1, producto="9")[1]["detail"]["codigo"] == "drop_cerrado"
    assert stock(db, BLANCO, "M") == 2


def cambiar(client, talla="L", variante=AZUL):
    return post(client, "talla", venta_id=VENTA, producto_id="410", talla_actual="M", talla_nueva=talla, variante_id_nueva=variante)


def test_cambio_de_talla_mueve_stock_sin_tocar_el_total(client, db):
    assert cambiar(client)[0] == 200
    assert stock(db, BLANCO, "M") == 3 and stock(db, AZUL, "L") == 0
    assert uno(db, "select talla || ' ' || color from crm.venta_items") == "L Azul"
    assert uno(db, "select total from crm.ventas") == 20
    assert cambiar(client)[1]["ya_aplicado"] is True
    assert stock(db, BLANCO, "M") == 3


def test_cambio_sin_stock_no_toca_nada(client, db):
    assert cambiar(client, variante=BLANCO)[1]["detail"]["codigo"] == "sin_stock"
    assert stock(db, BLANCO, "M") == 2 and uno(db, "select talla from crm.venta_items") == "M"


def test_disponibilidad(client, db):
    assert post(client, "disponibilidad", producto_id="410", disponible=False)[0] == 200
    assert uno(db, "select disponible from public.productos where id='410'") == 0
    assert post(client, "disponibilidad", producto_id="410", disponible=False)[1]["ya_aplicado"] is True
    assert post(client, "disponibilidad", producto_id="9", disponible=False)[1]["detail"]["codigo"] == "drop_cerrado"


def test_sin_token_no_se_corrige(client):
    assert client.post("/v1/correcciones/stock", json={}).status_code == 401


@pytest.fixture()
def lineas_devueltas(monkeypatch):
    """La funcion de Postgres no existe en SQLite: aqui solo se comprueba con que se llama."""
    hechas = []

    def falsa(conn, item_id, motivo, etiqueta):
        hechas.append(item_id)
        conn.execute(text("update crm.ventas set nota = nota || :n"), {"n": f" {etiqueta} devolucion"})
        return {"monto": 20, "compra_anulada": True}

    monkeypatch.setattr(gateway, "_devolver_linea", falsa)
    return hechas


def devolver(client, corregido=False, **cambios):
    datos = {"venta_id": VENTA, "producto_id": "410", "talla": "M", "stock_ya_corregido": corregido, "motivo": "no le quedo"}
    return post(client, "devolucion", **{**datos, **cambios})


def test_devolucion_repone_una_unidad_y_no_repite(client, db, lineas_devueltas):
    assert devolver(client)[1]["stock"] == 3
    assert devolver(client)[1]["ya_aplicado"] is True
    assert stock(db, BLANCO, "M") == 3 and lineas_devueltas == ["i1"]


def test_devolucion_con_stock_ya_corregido_no_suma_otra_vez(client, db, lineas_devueltas):
    assert devolver(client, corregido=True)[0] == 200
    assert stock(db, BLANCO, "M") == 2 and lineas_devueltas == ["i1"]


def test_devolucion_encuentra_el_color_si_la_variante_cambio(client, db, lineas_devueltas):
    with db.begin() as c:
        c.execute(text(f"update crm.venta_items set variante_id = '{'9' * 36}'"))
        c.execute(text(f"insert into public.inventario values ('{AZUL}','M',0,0,null)"))
    assert devolver(client)[0] == 200
    assert stock(db, BLANCO, "M") == 3 and stock(db, AZUL, "M") == 0


def test_devolucion_rechazos_no_tocan_nada(client, db, lineas_devueltas):
    assert devolver(client, talla="L")[1]["detail"]["codigo"] == "linea_no_clara"
    assert devolver(client, producto_id="9")[1]["detail"]["codigo"] == "drop_cerrado"
    with db.begin() as c:
        c.execute(text(f"insert into crm.abono_asignaciones values ('{VENTA}', 5)"))
    assert devolver(client)[1]["detail"]["codigo"] == "venta_abonada"
    assert stock(db, BLANCO, "M") == 2 and lineas_devueltas == []
