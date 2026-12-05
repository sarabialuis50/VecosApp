"""
Estado compartido de la Ruleta de Recompensas.

Vive en un módulo propio para que tanto server.py (endpoints) como el agente de IA
(whatsapp_agent.py) lean la misma configuración e historial sin importaciones circulares.

Nota: la configuración se persiste en fidelizacion_config.wheel_config y los
giros en ruleta_giros. Los stores en memoria son caché/fallback.
"""
from typing import Any, Dict, List

_WHEEL_CONFIG_STORE: Dict[str, Dict[str, Any]] = {}
_WHEEL_HISTORY_STORE: Dict[str, List[Dict[str, Any]]] = {}

DEFAULT_WHEEL_CONFIG_BACKEND = {
    "activo": True,
    "titulo": "Ruleta del Día",
    "subtitulo": "¡Gira y gana premios instantáneos para tu próximo pedido!",
    "tiros_gratis_dia": 1,
    "permitir_tiro_puntos": True,
    "costo_tiro_puntos": 30,
    "max_tiros_puntos_dia": 2,
    "compra_minima_cupon": 20000,
    "vigencia_horas": 48,
    "fecha_inicio": "",
    "fecha_fin": "",
    "segmentos": [
        {"id": 1, "label": "+5 Puntos", "emoji": "🎁", "tipo": "puntos", "valor": 5, "probabilidad": 20, "limite_diario": 999, "color": "#F97316", "textColor": "#FFFFFF", "costo_aprox": "Muy bajo", "costo_unitario": 0},
        {"id": 2, "label": "Regalo sorpresa", "emoji": "🎉", "tipo": "regalo", "valor": 0, "probabilidad": 10, "limite_diario": 10, "color": "#10B981", "textColor": "#FFFFFF", "costo_aprox": "Bajo", "costo_unitario": 3000},
        {"id": 3, "label": "Inténtalo mañana", "emoji": "🥴", "tipo": "nada", "valor": 0, "probabilidad": 20, "limite_diario": 999, "color": "#64748B", "textColor": "#FFFFFF", "costo_aprox": "Sin costo", "costo_unitario": 0},
        {"id": 4, "label": "10% descuento", "emoji": "🏷️", "tipo": "descuento", "valor": 10, "probabilidad": 15, "limite_diario": 30, "color": "#3B82F6", "textColor": "#FFFFFF", "costo_aprox": "Variable", "costo_unitario": 0},
        {"id": 5, "label": "Domicilio Gratis", "emoji": "🛵", "tipo": "domicilio_gratis", "valor": 0, "probabilidad": 10, "limite_diario": 20, "color": "#14B8A6", "textColor": "#FFFFFF", "costo_aprox": "Bajo-medio", "costo_unitario": 0},
        {"id": 6, "label": "15% descuento", "emoji": "🔥", "tipo": "descuento", "valor": 15, "probabilidad": 10, "limite_diario": 15, "color": "#8B5CF6", "textColor": "#FFFFFF", "costo_aprox": "Variable", "costo_unitario": 0},
        {"id": 7, "label": "Un intento más", "emoji": "🔄", "tipo": "reintento", "valor": 0, "probabilidad": 15, "limite_diario": 999, "color": "#EAB308", "textColor": "#FFFFFF", "costo_aprox": "Sin costo", "costo_unitario": 0},
    ],
}
