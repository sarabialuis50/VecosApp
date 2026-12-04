"""Construcción de mensajes de WhatsApp para el puente Baileys.

El puente envía texto libre; no se usan plantillas externas.
"""

import os

FRONTEND_URL = os.environ.get("FRONTEND_URL", "http://localhost:5173").rstrip("/")
BUSINESS_DEFAULT = "Veco's"


def _order_summary(**kwargs) -> str:
    lines = [
        f"🧾 *{kwargs.get('negocio_nombre', BUSINESS_DEFAULT)}*",
        f"Pedido: {kwargs.get('pedido_id', '')}",
        f"Cliente: {kwargs.get('cliente_nombre', '')}",
        f"Teléfono: {kwargs.get('cliente_telefono', '')}",
        "",
        "*Productos:*",
        str(kwargs.get('detalle_productos', '') or ''),
    ]
    for label, key in (
        ("Tamaños", "tamanos"),
        ("Adicionales", "adicionales"),
        ("Opciones", "opciones"),
    ):
        value = str(kwargs.get(key) or "").strip()
        if value:
            lines.append(f"{label}: {value}")

    lines.extend([
        "",
        f"Observaciones: {kwargs.get('observacion_pedido', 'Sin observaciones')}",
        f"Entrega: {kwargs.get('metodo_entrega', '')}",
        f"Dirección: {kwargs.get('direccion', '')}",
        f"Distancia: {kwargs.get('distancia', '')}",
        f"Obs. entrega: {kwargs.get('observacion_entrega', 'Sin observaciones')}",
        f"Pago: {kwargs.get('metodo_pago', 'Efectivo')}",
        f"Subtotal: {kwargs.get('subtotal', '$0')}",
        f"Envío: {kwargs.get('costo_envio', '$0')}",
        f"*Total: {kwargs.get('total', '$0')}*",
        f"Fecha: {kwargs.get('fecha', '')}",
    ])
    link = str(kwargs.get('link_seguimiento') or "").strip()
    if link:
        lines.append(f"Seguimiento: {link}")
    return "\n".join(lines)


def build_whatsapp_text(template_key: str, **kwargs) -> str:
    """Devuelve el texto del mensaje para el puente de WhatsApp."""
    if template_key == "codigo_verificacion":
        return (
            f"🔐 Tu código de verificación para {kwargs.get('negocio_nombre', BUSINESS_DEFAULT)} "
            f"es: {kwargs.get('otp_code', '')}\n\nVence en 10 minutos."
        )

    if template_key == "resumen_pedido":
        return _order_summary(**kwargs)

    if template_key == "fidelidad":
        return (
            f"🎉 Hola {kwargs.get('cliente_nombre', 'Cliente')}, "
            f"{kwargs.get('accion', 'has ganado puntos')} en "
            f"{kwargs.get('negocio_nombre', BUSINESS_DEFAULT)}. "
            f"Puntos: {kwargs.get('puntos', 0)}."
        )

    if template_key == "cumpleanos":
        return (
            f"🎂 ¡Feliz cumpleaños, {kwargs.get('cliente_nombre', 'Cliente')}! "
            f"Te desea {kwargs.get('negocio_nombre', BUSINESS_DEFAULT)}."
        )

    if template_key == "campana_marketing":
        message = str(kwargs.get('mensaje_personalizado') or "").strip()
        link = str(kwargs.get('link') or FRONTEND_URL).strip()
        return f"{message}\n\n{link}".strip()

    if template_key == "asignacion_repartidor":
        return (
            f"🛵 *Nuevo domicilio asignado*\n"
            f"Pedido: {kwargs.get('order_id_corto', '')}\n"
            f"Negocio: {kwargs.get('negocio_nombre', BUSINESS_DEFAULT)}\n"
            f"Cliente: {kwargs.get('cliente_nombre', '')} "
            f"({kwargs.get('cliente_telefono', '')})\n"
            f"Dirección: {kwargs.get('direccion_entrega', '')}\n"
            f"Abrir despacho: {kwargs.get('link_seguimiento', '')}"
        )

    if template_key == "seguimiento_cliente":
        return (
            f"🛵 *Tu pedido está en camino*\n"
            f"Pedido: {kwargs.get('order_id_corto', '')}\n"
            f"Repartidor: {kwargs.get('repartidor_nombre', '')}\n"
            f"Teléfono: {kwargs.get('repartidor_telefono', '')}\n"
            f"Seguimiento: {kwargs.get('link_seguimiento', '')}"
        )

    # Fallback genérico para futuras plantillas.
    parts = [f"{key}: {value}" for key, value in kwargs.items() if value]
    return "\n".join(parts)
