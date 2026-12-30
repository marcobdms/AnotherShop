-- 021: los agentes pueden registrar una devolucion, sin darles DELETE.
--
-- ai_ops sigue sin poder borrar nada por su cuenta: solo puede llamar a esta
-- funcion, que saca UNA prenda de una compra activa y deja siempre el historial
-- en crm.devoluciones. Si era la unica prenda, la compra queda anulada.
-- No toca el stock (lo decide la pasarela) y se niega si la compra ya tiene
-- abonos que habria que repartir de nuevo: eso se hace desde el panel.

create or replace function crm.devolver_linea(p_item uuid, p_motivo text, p_etiqueta text)
returns jsonb
language plpgsql security definer set search_path = '' as $$
declare
  linea     crm.venta_items%rowtype;
  venta     crm.ventas%rowtype;
  asignado  numeric;
  unica     boolean;
  anotacion text;
begin
  select v.* into venta from crm.ventas v
    join crm.venta_items i on i.venta_id = v.id
    where i.id = p_item for update of v;
  if not found or venta.estado <> 'activa' then
    raise exception 'devolucion: la prenda no esta en una compra activa';
  end if;
  select * into strict linea from crm.venta_items where id = p_item;

  select coalesce(sum(monto), 0) into asignado
    from crm.abono_asignaciones where venta_id = venta.id;
  if asignado > venta.total - linea.subtotal then
    raise exception 'devolucion: la compra ya tiene abonos asignados';
  end if;

  unica := not exists (
    select 1 from crm.venta_items where venta_id = venta.id and id <> p_item
  );
  insert into crm.devoluciones (venta_id, cliente_id, drop_nombre, producto_id, producto_ref,
    producto_nombre, color, talla, cantidad, monto, motivo, usuario)
  values (venta.id, venta.cliente_id, venta.drop_nombre, linea.producto_id, coalesce(linea.producto_ref, ''),
    linea.producto_nombre, coalesce(linea.color, ''), linea.talla, linea.cantidad, linea.subtotal,
    left(p_motivo, 200), 'claude');

  anotacion := format('%s devolucion %s %s (-$%s).', p_etiqueta, linea.producto_id, linea.talla, linea.subtotal);
  if unica then
    update crm.ventas set estado = 'anulada', anulada_en = now(),
      motivo_anulacion = left('Devolucion: ' || p_motivo, 200),
      nota = trim(coalesce(nota, '') || ' ' || anotacion)
      where id = venta.id;
  else
    delete from crm.venta_items where id = p_item;
    update crm.ventas set total = total - linea.subtotal,
      nota = trim(coalesce(nota, '') || ' ' || anotacion)
      where id = venta.id;
  end if;
  update crm.clientes set actualizado_en = now() where id = venta.cliente_id;
  return jsonb_build_object('monto', linea.subtotal, 'compra_anulada', unica);
end $$;

revoke all on function crm.devolver_linea(uuid, text, text) from public, anon, authenticated;
grant execute on function crm.devolver_linea(uuid, text, text) to ai_ops;
