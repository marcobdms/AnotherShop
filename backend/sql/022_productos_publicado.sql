-- 022 - "Activo" (se ve en la tienda) deja de ser lo mismo que "Agotado".
-- publicado = false: la prenda no sale en la tienda.
-- disponible = false: sale, marcada como Agotado.
alter table public.productos
  add column if not exists publicado boolean not null default true;

-- Arranque: en el Drop 1 lo que estaba apagado deja de verse. Drop 2 no cambia.
update public.productos
   set publicado = false
 where drop_nombre = 'Drop 1' and disponible = false;
