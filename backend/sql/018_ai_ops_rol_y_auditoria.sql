-- 018: rol restringido "ai_ops" (asistente en la nube) + historial de cambios.
--
-- * ai_ops solo puede registrar clientes/ventas/abonos, bajar stock y cambiar
--   productos.disponible (agotado). No puede borrar nada, ni leer admin_users,
--   tokens de Instagram ni el historial.
-- * public.audit_log guarda antes/despues de TODA escritura (de cualquier rol)
--   en las 7 tablas de negocio, para poder revisar y deshacer cambios.
-- * La contrasena NO va aqui: se fija aparte con ALTER ROLE ai_ops PASSWORD ...

-- ---------------------------------------------------------------- historial
create table if not exists public.audit_log (
  id         bigint generated always as identity primary key,
  creado_en  timestamptz not null default now(),
  tabla      text not null,
  operacion  text not null,
  fila_pk    jsonb,
  antes      jsonb,
  despues    jsonb,
  rol        text not null,
  app        text,
  txid       bigint not null default txid_current()
);
create index if not exists audit_log_creado_idx on public.audit_log (creado_en desc);
create index if not exists audit_log_rol_idx    on public.audit_log (rol, creado_en desc);
create index if not exists audit_log_tabla_idx  on public.audit_log (tabla, creado_en desc);

alter table public.audit_log enable row level security;
revoke all on public.audit_log from public, anon, authenticated;

create or replace function public.audit_trigger() returns trigger
language plpgsql security definer set search_path = public, pg_temp as $$
declare
  k   text;
  pk  jsonb := '{}'::jsonb;
  src jsonb;
begin
  if tg_op = 'UPDATE' and to_jsonb(old) = to_jsonb(new) then
    return null;
  end if;
  src := case when tg_op = 'DELETE' then to_jsonb(old) else to_jsonb(new) end;
  foreach k in array tg_argv loop
    pk := pk || jsonb_build_object(k, src -> k);
  end loop;
  insert into public.audit_log (tabla, operacion, fila_pk, antes, despues, rol, app)
  values (
    tg_table_schema || '.' || tg_table_name,
    tg_op,
    pk,
    case when tg_op in ('UPDATE', 'DELETE') then to_jsonb(old) end,
    case when tg_op in ('INSERT', 'UPDATE') then to_jsonb(new) end,
    session_user,
    current_setting('application_name', true)
  );
  return null;
end $$;
revoke all on function public.audit_trigger() from public, anon, authenticated;

drop trigger if exists audit_clientes           on crm.clientes;
drop trigger if exists audit_ventas             on crm.ventas;
drop trigger if exists audit_venta_items        on crm.venta_items;
drop trigger if exists audit_abonos             on crm.abonos;
drop trigger if exists audit_abono_asignaciones on crm.abono_asignaciones;
drop trigger if exists audit_productos          on public.productos;
drop trigger if exists audit_inventario         on public.inventario;

create trigger audit_clientes           after insert or update or delete on crm.clientes           for each row execute function public.audit_trigger('id');
create trigger audit_ventas             after insert or update or delete on crm.ventas             for each row execute function public.audit_trigger('id');
create trigger audit_venta_items        after insert or update or delete on crm.venta_items        for each row execute function public.audit_trigger('id');
create trigger audit_abonos             after insert or update or delete on crm.abonos             for each row execute function public.audit_trigger('id');
create trigger audit_abono_asignaciones after insert or update or delete on crm.abono_asignaciones for each row execute function public.audit_trigger('id');
create trigger audit_productos          after insert or update or delete on public.productos       for each row execute function public.audit_trigger('id');
create trigger audit_inventario         after insert or update or delete on public.inventario      for each row execute function public.audit_trigger('variante_id', 'talla');

-- --------------------------------------------------------------------- rol
do $$
begin
  if not exists (select 1 from pg_roles where rolname = 'ai_ops') then
    create role ai_ops login noinherit nosuperuser nocreatedb nocreaterole noreplication connection limit 5;
  end if;
end $$;

alter role ai_ops set statement_timeout = '20s';
alter role ai_ops set idle_in_transaction_session_timeout = '30s';
grant ai_ops to postgres;  -- para poder probarlo con SET ROLE

revoke all on all tables in schema crm    from ai_ops;
revoke all on all tables in schema public from ai_ops;

grant usage on schema crm, public to ai_ops;

-- CRM: registrar clientes, ventas, abonos (insert/update; nunca delete)
grant select, insert, update on crm.clientes, crm.ventas, crm.venta_items,
                                 crm.abonos, crm.abono_asignaciones to ai_ops;
grant select on crm.comprobantes_cliente, crm.clientes_balance, crm.clientes_balance_drop to ai_ops;

-- Catalogo: leer; bajar stock; marcar agotado (solo la columna disponible)
grant select on public.productos, public.variantes, public.inventario to ai_ops;
grant update on public.inventario to ai_ops;
grant update (disponible) on public.productos to ai_ops;

-- RLS esta activo en todas las tablas: sin politica el rol no veria nada.
do $$
declare t text;
begin
  foreach t in array array[
    'crm.clientes','crm.ventas','crm.venta_items','crm.abonos','crm.abono_asignaciones',
    'crm.comprobantes_cliente','public.productos','public.variantes','public.inventario'
  ] loop
    execute format('drop policy if exists ai_ops_all on %s', t);
    execute format('create policy ai_ops_all on %s to ai_ops using (true) with check (true)', t);
  end loop;
end $$;

-- FOR UPDATE sobre productos JOIN variantes exige UPDATE en cada tabla bloqueada.
-- Se concede solo sobre la columna "orden" (inocua) para poder tomar el lock.
grant update (orden) on public.variantes to ai_ops;
