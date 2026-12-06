-- Historial de intentos de publicacion en Instagram (exitosos y fallidos).
create table if not exists public.instagram_log (
  id         bigserial primary key,
  creado_en  timestamptz not null default now(),
  producto_id text not null,
  nombre     text,
  ok         boolean not null,
  usuario    text,
  detalle    jsonb not null default '{}'::jsonb
);

alter table public.instagram_log enable row level security;
revoke all on public.instagram_log from anon, authenticated;
