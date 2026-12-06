-- FASE 2 - ejecutar SOLO cuando el login nuevo este desplegado y probado.
-- Cierra la lectura publica de public.admin_users: hasta ahora cualquiera con la
-- anon key (que viaja en el JavaScript de la web) podia leer usuarios y contrasenas.
-- El backend se conecta con un rol privilegiado y no se ve afectado.

drop policy if exists "Allow anon select" on public.admin_users;
drop policy if exists "Allow anon select admin_users" on public.admin_users;

do $$
begin
  if exists (select 1 from pg_roles where rolname = 'anon') then
    revoke all on public.admin_users from anon;
  end if;
  if exists (select 1 from pg_roles where rolname = 'authenticated') then
    revoke all on public.admin_users from authenticated;
  end if;
end $$;
