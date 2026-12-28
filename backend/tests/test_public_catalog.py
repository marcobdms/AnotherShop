from app import main


def test_public_catalog_never_leaks_internal_data(monkeypatch):
    monkeypatch.setattr(main, "trending_product_ids", lambda: set())
    catalog = {
        "meta": {
            "marca": "M", "whatsapp": "1", "whatsapp_mensaje": "hola", "paypal": "p", "recargo_paypal": "r",
            "pagos": {"metodos": [{"datos": [{"valor": "cuenta-secreta"}]}]},
        },
        "filtros": {"tallas": ["M"], "generos": []},
        "productos": [{"id": "1", "ref": "R", "precio": 20.0, "precio_coste": 7.0, "meta_id": "x", "drop": "Drop 2", "disponible": True}],
        "historial": [{"usuario": "admin-secreto"}],
    }
    monkeypatch.setattr(main, "load_catalog", lambda: catalog)
    monkeypatch.setattr(main, "load_inventory", lambda: {"1": {"variantes": [{"color": "Negro", "tallas": {"M": 1}}]}})

    out = main.get_catalog()

    assert set(out) == {"meta", "filtros", "productos"}
    text = str(out)
    for secret in ("cuenta-secreta", "admin-secreto", "precio_coste", "meta_id", "pagos"):
        assert secret not in text
    # lo que si usan la web y la app de iOS
    assert out["meta"]["marca"] == "M" and out["meta"]["whatsapp_mensaje"] == "hola"
    producto = out["productos"][0]
    assert producto["ref"] == "R" and producto["drop"] == "Drop 2" and producto["variante_color"] == "Negro"
