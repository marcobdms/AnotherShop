"""Chatear con el bot desde la terminal, sin WhatsApp.

    TIENDA_API_URL=https://... ANTHROPIC_API_KEY=... BOT_FICHA=ficha.md python simular.py
"""
from app.cerebro import Cerebro
from app.main import leer_ficha
from app.tienda import Tienda

cerebro = Cerebro(Tienda(), leer_ficha())
historial: list[dict[str, str]] = []
while True:
    try:
        texto = input("clienta> ").strip()
    except (EOFError, KeyboardInterrupt):
        break
    if not texto:
        continue
    historial.append({"role": "user", "content": texto})
    r = cerebro.responder(historial[-12:])
    historial.append({"role": "assistant", "content": r.texto})
    print("bot>", r.texto)
    if r.escalar:
        print(f"    [pasada a una persona: {r.escalar}]")
