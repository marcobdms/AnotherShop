# Copias de seguridad diarias

Servicio aparte en Coolify. Cada dia a las 03:00 (Venezuela) hace `pg_dump` de los esquemas `public` y `crm` y lo guarda en el volumen `/backups`:

- `anothershop-AAAA-MM-DD.dump` (formato custom, comprimido) + `.sha256`.
- **Una por dia, nunca se sobreescribe ni se borra ninguna** (la base pesa muy poco).
- Cada copia se comprueba con `pg_restore --list` antes de publicarse.
- Usa el rol `backup_ro` (solo lectura). La conexion va en la variable `BACKUP_DATABASE_URL` (puerto 5432 del pooler, modo sesion).
- El contenedor se marca *unhealthy* en Coolify si pasan mas de 36 h sin una copia correcta.

No incluye: Supabase Storage (imagenes de comprobantes) ni el esquema `auth`.

## Restaurar

```sh
pg_restore --no-owner --dbname "postgresql://..." anothershop-2026-12-26.dump
```
Despues, volver a aplicar los roles/permisos de `backend/sql/018_*.sql` si la base destino es nueva.
