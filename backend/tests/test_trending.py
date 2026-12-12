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
            self.id = pid

    class FakeResult:
        def __init__(self, ids):
            self._ids = ids

        def __iter__(self):
            return iter([FakeRow(i) for i in self._ids])

    class FakeConn:
        def execute(self, stmt, params=None):
            if params is not None:
                capturado.update(params)
                return FakeResult(["397", "441"])
            return FakeResult(["003"])  # la curaduria manual (A&F / MNG logo)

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
    assert ids == {"397", "441", "003"}
    assert capturado == {"drop": "Drop 2", "minimo": 2}


def test_manual_trending_ids_filtra_abercrombie_y_mango_con_logo(monkeypatch):
    from app import catalog_repository

    capturado_sql = {}

    class FakeRow:
        def __init__(self, pid):
            self.id = pid

    class FakeConn:
        def execute(self, stmt):
            capturado_sql['texto'] = str(stmt)
            return [FakeRow("437"), FakeRow("402")]

    ids = catalog_repository._manual_trending_ids(FakeConn())
    assert ids == {"437", "402"}
    assert "A&F" in capturado_sql['texto']
    assert "MNG" in capturado_sql['texto']
    assert "LOGO" in capturado_sql['texto']
