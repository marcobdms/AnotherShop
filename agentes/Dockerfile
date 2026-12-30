# Contexto de build: la RAIZ del repositorio. Fusiona bridge/, agent_gateway/ y bot/.
FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 PIP_NO_CACHE_DIR=1 \
    BRIDGE_DB=/data/bridge.db BRIDGE_DROP_PRIVS=1
WORKDIR /srv
RUN pip install fastapi==0.115.0 uvicorn==0.30.6 "pydantic>=2.7,<3" "sqlalchemy>=2.0,<3.0" "psycopg[binary]>=3.2,<4.0" tzdata \
     "httpx>=0.27,<1" "anthropic>=2,<3" "pillow>=11.3,<13" \
 && mkdir -p /data

# Puente (paquete bridge_app: evita chocar con backend/app) y pasarela.
COPY bridge/app /srv/bridge_app
COPY backend/app/database.py backend/app/drops.py backend/app/catalog_repository.py backend/app/crm_repository.py /srv/app/
COPY agent_gateway/gateway.py agent_gateway/reportes.py /srv/
COPY bot/app /srv/bot_app
COPY agentes/main.py /srv/main.py

VOLUME ["/data"]
EXPOSE 8080
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
  CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8080/health', timeout=4).status==200 else 1)"
# Arranca como root solo para ajustar /data; el puente baja a uid 10001 antes de abrir la base.
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8080", "--proxy-headers", "--forwarded-allow-ips", "*"]
