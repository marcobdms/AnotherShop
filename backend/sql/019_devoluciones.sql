-- 019: devoluciones de prendas.
--
-- Una devolucion saca la prenda de la compra (baja el total, repone stock) pero
-- deja HISTORIAL aqui, para que cualquier agente o persona que lea el CRM vea
-- que esa prenda existio, se devolvio y por que. Sin esta tabla, quitar una
-- prenda de una compra no dejaba ningun rastro.

create table if not exists crm.devoluciones (
  id uuid primary key default gen_random_uuid(),
  venta_id uuid not null references crm.ventas(id),
  cliente_id uuid not null references crm.clientes(id),
  drop_nombre text not null,
  producto_id text not null,
  producto_ref text not null default '',
  producto_nombre text not null,
  color text not null default '',
  talla text not null default '',
  cantidad integer not null check (cantidad > 0),
  monto numeric(12,2) not null check (monto >= 0),
  motivo text not null default '',
  usuario text not null default 'admin',
  creada_en timestamptz not null default now()
);

create index if not exists ix_devoluciones_cliente on crm.devoluciones (cliente_id, creada_en desc);
create index if not exists ix_devoluciones_venta on crm.devoluciones (venta_id);

comment on table crm.devoluciones is
  'Prendas devueltas por clientes. La prenda sale de la compra (venta_items) y de crm.ventas.total; aqui queda el historial.';

alter table crm.devoluciones enable row level security;

drop trigger if exists audit_devoluciones on crm.devoluciones;
create trigger audit_devoluciones after insert or update or delete on crm.devoluciones
  for each row execute function public.audit_trigger('id');

-- El rol restringido de los agentes puede leer el historial (no escribirlo).
grant select on crm.devoluciones to ai_ops;
drop policy if exists ai_ops_all on crm.devoluciones;
create policy ai_ops_all on crm.devoluciones to ai_ops using (true) with check (true);
