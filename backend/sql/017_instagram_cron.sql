-- Cron de publicacion automatica en Instagram: configuracion editable desde el
-- CRM y registro de disparos (para no publicar dos veces el mismo horario).
-- Solo las usa el backend (conexion directa); RLS activada y sin politicas.

create table if not exists public.instagram_cron (
  id             int primary key default 1 check (id = 1),
  activo         boolean not null default true,
  cantidad       int not null default 1 check (cantidad between 1 and 3),
  horarios       text[] not null default '{"20:00"}',
  zona_horaria   text not null default 'America/Caracas',
  prueba_en      timestamptz,
  prueba_hecha   boolean not null default false,
  actualizado_en timestamptz not null default now()
);

insert into public.instagram_cron (id, activo, cantidad, horarios, prueba_en)
values (1, true, 1, '{"20:00"}', '2026-12-13 03:00:00+00')
on conflict (id) do nothing;

create table if not exists public.instagram_cron_runs (
  fecha        date not null,
  hora         text not null,
  tipo         text not null default 'horario',
  ejecutado_en timestamptz not null default now(),
  resultado    jsonb not null default '{}'::jsonb,
  primary key (fecha, hora, tipo)
);

alter table public.instagram_cron enable row level security;
alter table public.instagram_cron_runs enable row level security;
revoke all on public.instagram_cron from anon, authenticated;
revoke all on public.instagram_cron_runs from anon, authenticated;
