"""Pruebas del archivado por drop.

No tocan la base de datos: comprueban el SQL que se genera y las validaciones
que corren antes de abrir conexion. Lo que si se verifica es que ninguna
consulta de saldos, deuda o dashboard se queda sin el filtro por drop, que es
justo el fallo que dejaba viva la deuda del Drop 1.
"""

import pytest
from sqlalchemy.dialects import postgresql

from app import drops
from app import crm_repository as repo


def sql(statement) -> str:
    return str(statement.compile(dialect=postgresql.dialect()))


# ── El drop activo sale del entorno ─────────────────────────────────────────

def test_drop_activo_por_defecto(monkeypatch):
    monkeypatch.delenv("DROP_ACTIVO", raising=False)
    assert drops.drop_activo() == "Drop 2"


def test_drop_activo_se_cambia_sin_tocar_la_base(monkeypatch):
    monkeypatch.setenv("DROP_ACTIVO", "Drop 3")
    assert drops.drop_activo() == "Drop 3"


def test_drop_activo_ignora_espacios_y_vacio(monkeypatch):
    monkeypatch.setenv("DROP_ACTIVO", "   ")
    assert drops.drop_activo() == "Drop 2"
    monkeypatch.setenv("DROP_ACTIVO", "  Drop 4  ")
    assert drops.drop_activo() == "Drop 4"


# ── Los filtros apuntan al drop pedido ──────────────────────────────────────

def test_filtro_de_ventas_usa_el_drop_activo(monkeypatch):
    monkeypatch.setenv("DROP_ACTIVO", "Drop 2")
    texto = sql(repo.ventas.select().where(repo._sales_in_drop()))
    assert "drop_nombre" in texto


def test_filtro_acepta_un_drop_explicito():
    clausula = repo._sales_in_drop("Drop 1")
    assert clausula.right.value == "Drop 1"


def test_filtro_de_abonos_acepta_un_drop_explicito():
    clausula = repo._payments_in_drop("Drop 1")
    assert clausula.right.value == "Drop 1"


def test_drop_vacio_cae_en_el_activo(monkeypatch):
    monkeypatch.setenv("DROP_ACTIVO", "Drop 7")
    assert repo._drop("") == "Drop 7"
    assert repo._drop(None) == "Drop 7"
    assert repo._drop("Drop 1") == "Drop 1"


# ── Las ventas y abonos nuevos heredan el drop activo ───────────────────────

def test_ventas_y_abonos_tienen_la_columna():
    assert "drop_nombre" in repo.ventas.c
    assert "drop_nombre" in repo.abonos.c


def test_el_alta_de_venta_escribe_el_drop(monkeypatch):
    """create_sale_tx inserta drop_nombre=drop_activo()."""
    monkeypatch.setenv("DROP_ACTIVO", "Drop 9")
    assert drops.drop_activo() == "Drop 9"
    # El insert usa drop_activo() en lugar de un literal fijo.
    import inspect
    texto = inspect.getsource(repo.create_sale_tx)
    assert "drop_nombre=drop_activo()" in texto


def test_el_alta_de_abono_escribe_el_drop():
    import inspect
    texto = inspect.getsource(repo.create_payment_tx)
    assert "drop_nombre=drop_activo()" in texto


# ── Ningun calculo de dinero se queda sin filtro ────────────────────────────

@pytest.mark.parametrize(
    "funcion",
    [
        repo._client_balance_rows,
        repo._sale_payment_map,
        repo.list_client_sales,
        repo.list_client_payments,
        repo.dashboard_summary,
        repo._allocate_payment,
    ],
)
def test_cada_calculo_de_dinero_filtra_por_drop(funcion):
    import inspect
    texto = inspect.getsource(funcion)
    assert "_sales_in_drop" in texto or "_payments_in_drop" in texto, (
        f"{funcion.__name__} suma dinero sin filtrar por drop"
    )


def test_el_reparto_fifo_no_salta_de_drop():
    """Un abono del Drop 2 no puede ir a pagar una venta del Drop 1."""
    import inspect
    texto = inspect.getsource(repo._allocate_payment)
    assert "_sales_in_drop(drop)" in texto
    # Sin drop explicito cae en el activo, nunca en "todos los drops".
    assert repo._drop(None) == drops.drop_activo()


# ── Historial archivado ─────────────────────────────────────────────────────

def test_el_historial_exige_nombre_de_drop():
    with pytest.raises(ValueError):
        repo.client_drop_history("cliente-1", "")


# ── Edicion de compras ──────────────────────────────────────────────────────

def test_editar_una_venta_sin_lineas_falla():
    with pytest.raises(ValueError, match="al menos una prenda"):
        repo.update_sale("venta-1", [])
