-- 020: endurecimiento tras la auditoria de seguridad (28-dic-2026)
--  1) public.favorites: anon/authenticated no necesitan TRUNCATE, TRIGGER ni REFERENCES
--     (TRUNCATE ignora RLS: cualquiera con la clave publica podia vaciar la tabla).
--  2) Historial (public.audit_log) para admin_users y configuracion_catalogo.
--     admin_users se audita SIN guardar claves ni hashes: solo quien cambio y si cambio la clave.

revoke truncate, trigger, references on public.favorites from anon, authenticated;

create or replace function public.audit_trigger_admin_users() returns trigger
language plpgsql security definer set search_path = public, pg_temp as $$
declare
  uname  text := coalesce(case when tg_op = 'DELETE' then old.username else new.username end, '?');
  antes  jsonb;
  despues jsonb;
begin
  if tg_op = 'UPDATE' and to_jsonb(old) = to_jsonb(new) then
    return null;
  end if;
  if tg_op in ('UPDATE', 'DELETE') then
    antes := jsonb_build_object('username', old.username);
  end if;
  if tg_op in ('INSERT', 'UPDATE') then
    despues := jsonb_build_object('username', new.username, 'tiene_hash', new.password_hash is not null);
    if tg_op = 'UPDATE' then
      despues := despues || jsonb_build_object(
        'hash_cambiado', old.password_hash is distinct from new.password_hash,
        'clave_en_claro_cambiada', old.password is distinct from new.password
      );
    end if;
  end if;
  insert into public.audit_log (tabla, operacion, fila_pk, antes, despues, rol, app)
  values ('public.admin_users', tg_op, jsonb_build_object('username', uname), antes, despues,
          session_user, current_setting('application_name', true));
  return null;
end $$;

revoke all on function public.audit_trigger_admin_users() from public, anon, authenticated;

drop trigger if exists audit_admin_users on public.admin_users;
create trigger audit_admin_users after insert or update or delete on public.admin_users
  for each row execute function public.audit_trigger_admin_users();

drop trigger if exists audit_configuracion_catalogo on public.configuracion_catalogo;
create trigger audit_configuracion_catalogo after insert or update or delete on public.configuracion_catalogo
  for each row execute function public.audit_trigger('id');
