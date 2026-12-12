import pytest

from app import instagram_cron


def test_validar_horario_normaliza_y_rechaza_invalidos():
    assert instagram_cron._validar_horario("9:5") == "09:05"
    assert instagram_cron._validar_horario(" 20:00 ") == "20:00"
    with pytest.raises(ValueError):
        instagram_cron._validar_horario("25:00")
    with pytest.raises(ValueError):
        instagram_cron._validar_horario("20")


def test_update_config_rechaza_mas_de_tres_publicaciones_al_dia():
    # 2 horarios x 2 por disparo = 4: por encima del limite de seguridad anti-spam.
    with pytest.raises(ValueError, match="spam"):
        instagram_cron.update_config(activo=True, cantidad=2, horarios=["13:00", "20:00"], prueba_en=None)


def test_update_config_acepta_el_limite_de_tres(monkeypatch):
    llamadas = []

    class FakeConn:
        def execute(self, *a, **k):
            llamadas.append((a, k))

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    class FakeEngine:
        def begin(self):
            return FakeConn()

    monkeypatch.setattr(instagram_cron, "get_engine", lambda: FakeEngine())
    monkeypatch.setattr(instagram_cron, "get_config", lambda: {"horarios": ["13:00", "20:00", "22:00"]})
    # 3 horarios x 1 por disparo = 3: justo en el limite, debe pasar la validacion.
    instagram_cron.update_config(activo=True, cantidad=1, horarios=["13:00", "20:00", "22:00"], prueba_en=None)
    assert llamadas  # llego a tocar la base: no fue rechazado por la validacion
