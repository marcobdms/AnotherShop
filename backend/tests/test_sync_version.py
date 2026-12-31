"""/import no puede pisar ventas ni correcciones hechas despues de cargar."""

from unittest.mock import MagicMock, patch

import pytest

from app import catalog_repository as repo

PRODUCTO = {"id": "410", "nombre": "Camisa", "precio": 25.0}


def _version(stock):
    inventario = {"410": {"variantes": [{"color": "Blanco", "tallas": {"M": stock}}]}}
    with patch.object(repo, "_read_products", return_value=[PRODUCTO]), patch.object(
        repo, "_inventory_map", return_value=inventario
    ):
        return repo._catalog_version(MagicMock())


def test_la_huella_cambia_con_el_stock():
    assert _version(2) == _version(2)
    assert _version(2) != _version(1)


@pytest.mark.parametrize("version", ["", "vieja"])
def test_no_escribe_nada_si_el_catalogo_cambio(version):
    engine = MagicMock()
    conexion = engine.begin.return_value.__enter__.return_value
    with patch.object(repo, "get_engine", return_value=engine), patch.object(
        repo, "_catalog_version", return_value="actual"
    ):
        with pytest.raises(repo.CatalogoCambiado):
            repo.sync_all([], user="admin", version=version)
    # Solo el candado y el bloqueo de tablas.
    assert conexion.execute.call_count == 2


def test_cada_color_conserva_su_id():
    conexion = MagicMock()
    anterior = MagicMock(color="Blanco", id="id-de-siempre")
    conexion.execute.side_effect = [[anterior]] + [MagicMock()] * 10
    repo._replace_inventory(
        conexion,
        "410",
        [{"color": "blanco", "tallas": {"M": 1}}, {"color": "Rosa", "tallas": {"M": 1}}],
    )
    filas = [
        llamada.args[1]
        for llamada in conexion.execute.call_args_list
        if len(llamada.args) > 1
    ]
    assert filas[0][0]["variante_id"] == "id-de-siempre"
    assert filas[1][0]["variante_id"] != "id-de-siempre"


def test_sin_id_no_se_apropia_de_una_ficha_de_otro_drop():
    disponibles = {"410": {"ref": "R1", "nombre": "Camisa", "drop": "Drop 2"}}
    nueva = {"ref": "R1", "nombre": "Camisa", "drop": "Drop 3"}
    assert repo._pick_existing_product(nueva, disponibles, {}) is None
    assert repo._pick_existing_product({**nueva, "drop": "Drop 2"}, disponibles, {}) == "410"



def test_lo_apagado_no_sale_en_la_tienda():
    from app.main import _visibles
    prendas = [{"id": "1", "publicado": False}, {"id": "2", "publicado": True, "disponible": False}]
    assert [p["id"] for p in _visibles(prendas)] == ["2"]
