#!/bin/sh
# Copia diaria de la base de datos (esquemas public y crm) a /backups.
# - Una copia por dia: anothershop-AAAA-MM-DD.dump. Nunca se sobreescribe ni se borra ninguna.
# - Se escribe a un temporal y solo se publica si pg_restore la puede leer (copia verificada).
# - Usa un rol de SOLO LECTURA (BACKUP_DATABASE_URL). No toca nada de la base.
# Restaurar: pg_restore --no-owner --dbname "<destino>" anothershop-AAAA-MM-DD.dump
set -u

DIR="${BACKUP_DIR:-/backups}"
HOUR="${BACKUP_HOUR_UTC:-07}"   # 07:00 UTC = 03:00 en Venezuela
mkdir -p "$DIR"

if [ -z "${BACKUP_DATABASE_URL:-}" ]; then
  echo "[backup] falta BACKUP_DATABASE_URL: no hay nada que copiar" >&2
  exit 1
fi

run_backup() {
  day="$(date -u +%F)"
  final="$DIR/anothershop-$day.dump"
  [ -s "$final" ] && return 0
  tmp="$DIR/.tmp-$day.dump"
  rm -f "$tmp"
  echo "[backup] $(date -u +%FT%TZ) empezando copia de $day"
  if pg_dump --format=custom --compress=9 --no-owner \
        --schema=public --schema=crm \
        --dbname="$BACKUP_DATABASE_URL" --file="$tmp" \
     && pg_restore --list "$tmp" > /dev/null \
     && [ "$(stat -c %s "$tmp")" -gt 10000 ]; then
    mv "$tmp" "$final"
    ( cd "$DIR" && sha256sum "anothershop-$day.dump" > "anothershop-$day.dump.sha256" )
    touch "$DIR/.last_ok"
    echo "[backup] OK $final ($(stat -c %s "$final") bytes). Copias guardadas: $(ls "$DIR"/anothershop-*.dump | wc -l). Espacio libre: $(df -h "$DIR" | awk 'NR==2{print $4}')"
    return 0
  fi
  rm -f "$tmp"
  echo "[backup] FALLO la copia de $day (se reintenta en 30 min)" >&2
  return 1
}

# Al arrancar: si hoy aun no hay copia, hacerla ya. Despues, comprobar cada 30 min.
run_backup
while true; do
  sleep 1800
  if [ "$(date -u +%H)" -ge "$HOUR" ]; then
    run_backup
  fi
done
