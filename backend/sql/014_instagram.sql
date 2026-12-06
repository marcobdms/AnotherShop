-- Publicacion en Instagram: registro de lo publicado y token renovado.
-- Solo las usa el backend (conexion directa); RLS activada y sin politicas,
-- asi que la API publica de Supabase no puede leerlas.

create table if not exists public.instagram_posts (
  producto_id  text primary key,
  media_id     text not null,
  permalink    text,
  usuario      text,
  publicado_en timestamptz not null default now()
);

create table if not exists public.instagram_token (
  id             int primary key default 1 check (id = 1),
  token          text not null,
  expira_en      timestamptz not null,
  actualizado_en timestamptz not null default now()
);

alter table public.instagram_posts enable row level security;
alter table public.instagram_token enable row level security;
revoke all on public.instagram_posts from anon, authenticated;
revoke all on public.instagram_token from anon, authenticated;
