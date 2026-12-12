-- ============================================================================
-- 016 — Archivar el Drop 1: separar ventas y abonos por "drop"
-- ============================================================================
--
-- Problema: crm.ventas y crm.abonos no sabian a que drop pertenecian. Las
-- ventas del Drop 1 (27/07/2026) seguian contando como deuda viva en el
-- dashboard y en la ficha de cada cliente, aunque muchas se cobraron en mano y
-- nunca se registraron.
--
-- Solucion: etiquetar cada fila con su drop y que el backend solo sume el drop
-- activo. No se borra ni un dato ni un cliente: el Drop 1 queda archivado y
-- consultable desde el boton "Historial Drop 1".
--
-- La separacion es POR FECHA porque los productos del Drop 1 ya no existen en
-- public.productos y no hay forma de separarlos por producto. Corte:
-- 2026-12-01 (Drop 1 = todo el 27/07/2026; Drop 2 = desde el 12/12/2026).
--
-- Es idempotente: se puede ejecutar varias veces sin cambiar el resultado.
-- El SQL de reversa esta al final del archivo, comentado.
-- ============================================================================

begin;

-- ── 1. Copia de seguridad antes de tocar nada ───────────────────────────────
-- Copia completa e independiente. Si algo sale mal, los datos originales
-- siguen intactos aqui. Borrar este esquema cuando el Drop 2 este cerrado.
create schema if not exists backup_drop1_20261212;

create table if not exists backup_drop1_20261212.ventas as table crm.ventas;
create table if not exists backup_drop1_20261212.venta_items as table crm.venta_items;
create table if not exists backup_drop1_20261212.abonos as table crm.abonos;
create table if not exists backup_drop1_20261212.abono_asignaciones as table crm.abono_asignaciones;

comment on schema backup_drop1_20261212 is
  'Copia de crm.ventas/venta_items/abonos/abono_asignaciones tomada antes de la migracion 016 (archivado del Drop 1).';

-- ── 2. Columna drop_nombre ──────────────────────────────────────────────────
-- El default es solo una red de seguridad: el backend escribe siempre el drop
-- activo de forma explicita (DROP_ACTIVO). Si algun dia hay un Drop 3, el
-- default se queda obsoleto pero no rompe nada.
alter table crm.ventas add column if not exists drop_nombre text not null default 'Drop 2';
alter table crm.abonos add column if not exists drop_nombre text not null default 'Drop 2';

comment on column crm.ventas.drop_nombre is
  'Drop al que pertenece la venta. Solo el drop activo (DROP_ACTIVO en el backend) cuenta en saldos y totales.';
comment on column crm.abonos.drop_nombre is
  'Drop al que pertenece el abono. Solo el drop activo (DROP_ACTIVO en el backend) cuenta en saldos y totales.';

-- ── 3. Rellenar por fecha ───────────────────────────────────────────────────
-- Idempotente: solo toca filas anteriores al corte que no esten ya marcadas.
update crm.ventas
   set drop_nombre = 'Drop 1'
 where creada_en < timestamptz '2026-12-01 00:00:00+00'
   and drop_nombre is distinct from 'Drop 1';

update crm.abonos
   set drop_nombre = 'Drop 1'
 where creado_en < timestamptz '2026-12-01 00:00:00+00'
   and drop_nombre is distinct from 'Drop 1';

-- ── 4. Indices ──────────────────────────────────────────────────────────────
create index if not exists idx_crm_ventas_drop on crm.ventas (drop_nombre, creada_en desc);
create index if not exists idx_crm_ventas_cliente_drop on crm.ventas (cliente_id, drop_nombre);
create index if not exists idx_crm_abonos_drop on crm.abonos (drop_nombre, creado_en desc);
create index if not exists idx_crm_abonos_cliente_drop on crm.abonos (cliente_id, drop_nombre);

-- ── 5. Vista de saldos por drop ─────────────────────────────────────────────
-- crm.clientes_balance (vista antigua, sin drop) se deja intacta: ya no la usa
-- ningun codigo, pero puede haber consultas manuales guardadas que dependan de
-- ella. Para mirar saldos por drop a mano, usar esta:
create or replace view crm.clientes_balance_drop as
select
  c.id as cliente_id,
  c.nombre,
  d.drop_nombre,
  coalesce(v.total_comprado, 0)::numeric(12, 2) as total_comprado,
  coalesce(a.total_abonado, 0)::numeric(12, 2) as total_abonado,
  (coalesce(v.total_comprado, 0) - coalesce(a.total_abonado, 0))::numeric(12, 2) as deuda
from crm.clientes c
cross join (
  select drop_nombre from crm.ventas
  union
  select drop_nombre from crm.abonos
) d
left join (
  select cliente_id, drop_nombre, sum(total) as total_comprado
  from crm.ventas
  where estado = 'activa'
  group by cliente_id, drop_nombre
) v on v.cliente_id = c.id and v.drop_nombre = d.drop_nombre
left join (
  -- Mismo criterio que el backend: solo cuentan los abonos en USD o con
  -- conversion explicita (monto_usd).
  select cliente_id, drop_nombre, sum(coalesce(monto_usd, monto)) as total_abonado
  from crm.abonos
  where moneda = 'usd' or monto_usd is not null
  group by cliente_id, drop_nombre
) a on a.cliente_id = c.id and a.drop_nombre = d.drop_nombre
where coalesce(v.total_comprado, 0) <> 0 or coalesce(a.total_abonado, 0) <> 0;

commit;

-- ============================================================================
-- COMPROBACION (ejecutar despues de la migracion)
-- ============================================================================
-- Esperado con los datos del 12/12/2026:
--   Drop 1 | activa  |  18 | 1251.00
--   Drop 2 | activa  |  17 |  375.00
--   Drop 2 | anulada |   5 |   95.00
--
--   select drop_nombre, estado, count(*), sum(total)
--     from crm.ventas group by 1, 2 order by 1, 2;
--
-- Abonos: los 19 (852.00 USD) deben quedar todos en 'Drop 1'.
--
--   select drop_nombre, count(*), sum(coalesce(monto_usd, monto))
--     from crm.abonos group by 1;
--
-- Ningun cliente se pierde (deben seguir siendo 24):
--
--   select count(*) from crm.clientes;
--
-- ============================================================================
-- REVERSA (deshace la migracion; los datos originales siguen en el backup)
-- ============================================================================
-- begin;
--   drop view if exists crm.clientes_balance_drop;
--   drop index if exists crm.idx_crm_ventas_drop;
--   drop index if exists crm.idx_crm_ventas_cliente_drop;
--   drop index if exists crm.idx_crm_abonos_drop;
--   drop index if exists crm.idx_crm_abonos_cliente_drop;
--   alter table crm.ventas drop column if exists drop_nombre;
--   alter table crm.abonos drop column if exists drop_nombre;
-- commit;
--
-- Para restaurar los datos tal cual estaban (solo si hiciera falta):
--   begin;
--     truncate crm.abono_asignaciones, crm.venta_items, crm.abonos, crm.ventas;
--     insert into crm.ventas select * from backup_drop1_20261212.ventas;
--     insert into crm.venta_items select * from backup_drop1_20261212.venta_items;
--     insert into crm.abonos select * from backup_drop1_20261212.abonos;
--     insert into crm.abono_asignaciones select * from backup_drop1_20261212.abono_asignaciones;
--   commit;
-- ============================================================================
