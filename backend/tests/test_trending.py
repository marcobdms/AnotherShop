from app import main


def test_mark_trending_respeta_agotado(monkeypatch):
    monkeypatch.setattr(main, "trending_product_ids", lambda: {"1", "2", "3"})
    productos = [
        {"id": "1", "disponible": True},
        {"id": "2", "disponible": False},  # agotado: nunca se marca, aunque venda mucho
        {"id": "4", "disponible": True},   # no esta entre los que venden
    ]
    marcados = main._mark_trending(productos)
    por_id = {p["id"]: p["trending"] for p in marcados}
    assert por_id == {"1": True, "2": False, "4": False}


def test_trending_product_ids_filtra_por_drop_y_umbral(monkeypatch):
    from app import catalog_repository

    capturado = {}

    class FakeRow:
        def __init__(self, pid):
            self.producto_id = pid

    class FakeResult:
        def __iter__(self):
            return iter([FakeRow("397"), FakeRow("441")])

    class FakeConn:
        def execute(self, stmt, params):
            capturado.update(params)
            return FakeResult()

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    class FakeEngine:
        def connect(self):
            return FakeConn()

    monkeypatch.setattr(catalog_repository, "get_engine", lambda: FakeEngine())
    monkeypatch.setenv("DROP_ACTIVO", "Drop 2")
    ids = catalog_repository.trending_product_ids()
    assert ids == {"397", "441"}
    assert capturado == {"drop": "Drop 2", "minimo": 2}
