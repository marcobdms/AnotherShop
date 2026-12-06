-- Login de administradores en el servidor (bcrypt).
-- Aditiva y segura: la columna nace vacia y el codigo antiguo no la usa.
-- El backend migra cada contrasena en claro a hash en el primer login correcto y
-- destruye la contrasena original (la columna `password` es la clave primaria).
alter table public.admin_users add column if not exists password_hash text;
