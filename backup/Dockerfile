FROM postgres:17-alpine

# Solo cliente de Postgres (pg_dump / pg_restore). Sin puertos expuestos.
COPY backup.sh /usr/local/bin/backup.sh
RUN sed -i "s/\r$//" /usr/local/bin/backup.sh && chmod +x /usr/local/bin/backup.sh

ENV BACKUP_DIR=/backups \
    BACKUP_HOUR_UTC=07
VOLUME /backups

# Sano si hubo una copia correcta en las ultimas 36 horas.
HEALTHCHECK --interval=30m --timeout=10s --start-period=15m --start-interval=15s --retries=1 \
  CMD find /backups/.last_ok -mmin -2160 2>/dev/null | grep -q . || exit 1

CMD ["/bin/sh", "/usr/local/bin/backup.sh"]
