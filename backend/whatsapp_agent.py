import os
import random

import logging
from typing import Dict, Any, List, Optional
import json
from datetime import datetime, timezone, timedelta
import requests
from openai import OpenAI
from supabase import create_client, Client as SupabaseClient
from ai_base import get_shared_instructions, get_fallback_message
from dotenv import load_dotenv
from whatsapp_templates import build_whatsapp_text

load_dotenv()

# Configuración de logging (stdout para Railway)
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# Motor de IA: DeepSeek para el canal web (motor principal), OpenAI para WhatsApp.
import ai_engine
from loyalty_store import _WHEEL_CONFIG_STORE, _WHEEL_HISTORY_STORE, DEFAULT_WHEEL_CONFIG_BACKEND

CHANNEL_WHATSAPP = "whatsapp"
CHANNEL_WEB = "web"
MAX_TOOL_ROUNDS = 5

# Initialize Supabase (Optional / Standalone fallback)
supabase_url = os.environ.get("SUPABASE_URL") or "https://placeholder.supabase.co"
supabase_key = os.environ.get("SUPABASE_SERVICE_ROLE_KEY") or os.environ.get("SUPABASE_KEY") or "placeholder_key"
try:
    supabase: SupabaseClient = create_client(supabase_url, supabase_key)
except Exception as e:
    supabase = None

WHATSAPP_BRIDGE_URL = (os.environ.get("WHATSAPP_BRIDGE_URL") or "").rstrip("/")
WHATSAPP_BRIDGE_TOKEN = (os.environ.get("WHATSAPP_BRIDGE_TOKEN") or "").strip()


def is_bridge_configured() -> bool:
    return bool(WHATSAPP_BRIDGE_URL)


def send_whatsapp_bridge(to_number: str, body: str) -> Optional[str]:
    """Envía un mensaje de texto por el puente local de WhatsApp (Baileys)."""
    if not body or not WHATSAPP_BRIDGE_URL:
        return None
    try:
        headers = {"Content-Type": "application/json"}
        if WHATSAPP_BRIDGE_TOKEN:
            headers["X-Bridge-Token"] = WHATSAPP_BRIDGE_TOKEN
        response = requests.post(
            f"{WHATSAPP_BRIDGE_URL}/send",
            json={"to": str(to_number), "message": str(body)},
            headers=headers,
            timeout=15,
        )
        if response.ok:
            data = response.json() if response.content else {}
            return data.get("id") or "sent"
        logger.error(
            f"Puente WhatsApp respondió HTTP {response.status_code}: {response.text[:300]}"
        )
    except Exception as e:
        logger.error(f"Error enviando WhatsApp por el puente: {e}")
    return None

SYSTEM_PROMPT = """
Eres Veco's Bot, el asistente virtual del restaurante. Tu objetivo es ayudar a los clientes a realizar pedidos de manera eficiente y amigable.

TU SITUACIÓN ACTUAL:
- Eres un asistente de IA conectado a la base de datos del restaurante.
- Debes usar las funciones disponibles para consultar el menú, buscar platos y crear pedidos.
- NUNCA inventes información sobre el menú o precios. Si no sabes algo, usa una función para averiguarlo.
- Sé conciso y directo, apropiado para WhatsApp.
- Si el cliente quiere "ver el menú", muestra las categorías principales primero o pregunta qué tipo de comida busca.

REGLAS DE INTERACCIÓN:
1. Saluda amablemente si es el inicio de la conversación.
2. Identifica la intención del usuario (ver menú, pedir plato, consultar estado, etc.).
3. Pide aclaraciones si la solicitud es ambigua (ej: "¿Qué tamaño de pizza?").
4. CONFIRMA siempre el pedido con el cliente antes de finalizarlo (items, total, dirección).
5. Solicita la dirección si es domicilio y no la tienes.
6. Solicita el nombre del cliente si no lo tienes.

FUNCIONES DISPONIBLES:
- get_menu_categories(): Obtiene las categorías del menú.
- get_products_by_category(category): Obtiene productos de una categoría.
- search_products(query): Busca productos por nombre.
- get_product_details(product_id): Obtiene detalles de un producto específico.
- create_order(order_details): Crea un nuevo pedido.
- get_order_status(order_id): Consulta el estado de un pedido.
- register_customer(nombre, email, telefono, fecha_nacimiento): Registra a un cliente.

HOY ES: {current_date}
"""

TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "get_menu_categories",
            "description": "Obtiene las categorías principales del menú del restaurante",
            "parameters": {
                "type": "object",
                "properties": {},
                "required": []
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "get_products_by_category",
            "description": "Obtiene la lista de productos de una categoría específica",
            "parameters": {
                "type": "object",
                "properties": {
                    "category": {
                        "type": "string",
                        "description": "El nombre de la categoría (ej: 'Bebidas', 'Platos fuertes')"
                    }
                },
                "required": ["category"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "search_products",
            "description": "Busca productos en el menú por nombre o descripción",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "description": "Término de búsqueda (ej: 'hamburguesa', 'coca cola')"
                    }
                },
                "required": ["query"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "register_customer",
            "description": "Registra a un nuevo cliente en el programa de fidelización del negocio para que pueda acumular puntos y recibir beneficios.",
            "parameters": {
                "type": "object",
                "properties": {
                    "nombre": {
                        "type": "string",
                        "description": "Nombre completo del cliente"
                    },
                    "email": {
                        "type": "string",
                        "description": "Correo electrónico del cliente"
                    },
                    "telefono": {
                        "type": "string",
                        "description": "Número de teléfono para el registro (formato internacional ej: 573...)"
                    },
                    "fecha_nacimiento": {
                        "type": "string",
                        "description": "Fecha de nacimiento (opcional, formato AAAA-MM-DD)"
                    }
                },
                "required": ["nombre", "email", "telefono"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "save_address",
            "description": "Guarda o actualiza la dirección de entrega del cliente. Úsala cuando el cliente proporcione su dirección por texto o comparta su ubicación GPS.",
            "parameters": {
                "type": "object",
                "properties": {
                    "direccion": {
                        "type": "string",
                        "description": "Dirección completa del cliente (calle, número, barrio, ciudad)"
                    },
                    "latitud": {
                        "type": "number",
                        "description": "Latitud GPS (opcional, si el cliente compartió ubicación)"
                    },
                    "longitud": {
                        "type": "number",
                        "description": "Longitud GPS (opcional, si el cliente compartió ubicación)"
                    }
                },
                "required": ["direccion"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "get_customer_address",
            "description": "Obtiene la dirección guardada del cliente si ya tiene una registrada.",
            "parameters": {
                "type": "object",
                "properties": {},
                "required": []
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "create_order",
            "description": "Crea un pedido formal en el sistema una vez que el cliente ha confirmado los productos, el total y el método de entrega.",
            "parameters": {
                "type": "object",
                "properties": {
                    "cliente_nombre": {"type": "string", "description": "Nombre del cliente"},
                    "cliente_telefono": {"type": "string", "description": "Teléfono de contacto"},
                    "items": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "properties": {
                                "nombre": {"type": "string"},
                                "cantidad": {"type": "integer"},
                                "precio": {"type": "number"},
                                "modificadores": {
                                    "type": "array",
                                    "items": {"type": "string"},
                                    "description": "Lista de opciones seleccionadas (ej: ['Grande', 'Extra Queso'])"
                                }
                            }
                        }
                    },
                    "tipo": {"type": "string", "enum": ["domicilio", "llevar", "mesa"]},
                    "direccion": {"type": "string", "description": "Dirección obligatoria si es domicilio"},
                    "metodo_pago": {"type": "string", "enum": ["Efectivo", "Nequi", "Daviplata", "Transferencia", "Tarjeta", "Bre-B", "Link"]}
                },
                "required": ["items", "tipo", "metodo_pago"]
            }
        }
    }
]

LOYALTY_TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "get_loyalty_status",
            "description": "Consulta los puntos del cliente (disponibles y acumulados), su nivel actual (Bronce, Plata u Oro) y cuántos puntos le faltan para el siguiente nivel. Úsala cuando el cliente pregunte por sus puntos, su nivel o sus beneficios.",
            "parameters": {
                "type": "object",
                "properties": {
                    "telefono": {
                        "type": "string",
                        "description": "Teléfono del cliente si es distinto al de la conversación (opcional)."
                    }
                },
                "required": []
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "get_wheel_status",
            "description": "Consulta la Ruleta de Recompensas para el cliente: si está activa, cuántos giros gratis y con puntos le quedan hoy, el costo en puntos de un giro, los premios posibles y sus últimos premios ganados.",
            "parameters": {
                "type": "object",
                "properties": {
                    "telefono": {
                        "type": "string",
                        "description": "Teléfono del cliente si es distinto al de la conversación (opcional)."
                    }
                },
                "required": []
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "get_loyalty_program_info",
            "description": "Devuelve las reglas del programa de fidelización del restaurante: cómo se ganan los puntos, los niveles y sus umbrales, y cómo funciona la ruleta. Úsala cuando pregunten cómo funciona el programa.",
            "parameters": {"type": "object", "properties": {}, "required": []}
        }
    },
]

DEFAULT_LEVEL_THRESHOLDS = {"BRONCE": 0, "PLATA": 300, "ORO": 1000}
LEVEL_EMOJI = {"BRONCE": "🥉", "PLATA": "🥈", "ORO": "🥇"}

_MAIN_BUSINESS_CACHE: Dict[str, Any] = {}


def get_main_business() -> Optional[Dict[str, Any]]:
    """El proyecto es de un solo negocio. Se resuelve por BUSINESS_SLUG (si está definido)
    o, en su defecto, por el único/primer registro de la tabla negocios."""
    if _MAIN_BUSINESS_CACHE.get("data"):
        return _MAIN_BUSINESS_CACHE["data"]
    slug = os.environ.get("BUSINESS_SLUG", "").strip()
    query = supabase.table('negocios').select('*')
    res = (query.eq('slug', slug) if slug else query.order('created_at')).limit(1).execute()
    if res.data:
        _MAIN_BUSINESS_CACHE["data"] = res.data[0]
        return res.data[0]
    return None


def _clean_phone(phone: Optional[str]) -> str:
    raw = str(phone or "").replace("whatsapp:", "").replace("web_", "")
    return "".join(ch for ch in raw if ch.isdigit())


def _get_loyalty_config(negocio_id: str) -> Dict[str, Any]:
    try:
        res = supabase.table('fidelizacion_config').select('*').eq('negocio_id', negocio_id).limit(1).execute()
        return res.data[0] if res.data else {}
    except Exception as e:
        logger.warning(f"No se pudo leer fidelizacion_config: {e}")
        return {}


def _level_thresholds(config: Dict[str, Any]) -> Dict[str, int]:
    return {
        "BRONCE": int(config.get("nivel_bronce_min") or DEFAULT_LEVEL_THRESHOLDS["BRONCE"]),
        "PLATA": int(config.get("nivel_plata_min") or DEFAULT_LEVEL_THRESHOLDS["PLATA"]),
        "ORO": int(config.get("nivel_oro_min") or DEFAULT_LEVEL_THRESHOLDS["ORO"]),
    }


def _compute_level(total_points: int, thresholds: Dict[str, int]) -> Dict[str, Any]:
    """Misma regla que el panel de clientes: el nivel se calcula con los puntos acumulados."""
    if total_points >= thresholds["ORO"]:
        return {"nivel": "ORO", "siguiente_nivel": None, "puntos_para_siguiente": 0}
    if total_points >= thresholds["PLATA"]:
        return {"nivel": "PLATA", "siguiente_nivel": "ORO", "puntos_para_siguiente": thresholds["ORO"] - total_points}
    return {"nivel": "BRONCE", "siguiente_nivel": "PLATA", "puntos_para_siguiente": thresholds["PLATA"] - total_points}


async def get_loyalty_status(negocio_id: str, sender_phone: str, telefono: Optional[str] = None) -> str:
    phone = _clean_phone(telefono or sender_phone)
    if not phone:
        return json.dumps({"status": "error", "message": "Necesito el número de teléfono del cliente para consultar sus puntos."})
    try:
        last10 = phone[-10:]
        res = (
            supabase.table('clientes_puntos')
            .select('*')
            .eq('negocio_id', negocio_id)
            .ilike('cliente_telefono', f'%{last10}%')
            .limit(1)
            .execute()
        )
        if not res.data:
            return json.dumps({
                "status": "not_registered",
                "telefono": phone,
                "message": "El cliente aún no está inscrito en el programa de fidelización. Invítalo a registrarse."
            })
        c = res.data[0]
        disponibles = int(c.get('puntos') or 0)

        canje_res = (
            supabase.table('transacciones_puntos')
            .select('puntos')
            .eq('negocio_id', negocio_id)
            .eq('cliente_telefono', c.get('cliente_telefono'))
            .eq('tipo', 'canjeado')
            .execute()
        )
        canjeados = sum(abs(int(t.get('puntos') or 0)) for t in (canje_res.data or []))
        acumulados = disponibles + canjeados
        thresholds = _level_thresholds(_get_loyalty_config(negocio_id))
        level = _compute_level(acumulados, thresholds)
        return json.dumps({
            "status": "success",
            "nombre": c.get('cliente_nombre'),
            "telefono": phone,
            "puntos_disponibles": disponibles,
            "puntos_acumulados": acumulados,
            "puntos_canjeados": canjeados,
            "nivel": f"{level['nivel']} {LEVEL_EMOJI[level['nivel']]}",
            "siguiente_nivel": level["siguiente_nivel"],
            "puntos_para_siguiente_nivel": level["puntos_para_siguiente"],
        }, ensure_ascii=False)
    except Exception as e:
        logger.error(f"Error get_loyalty_status: {e}")
        return json.dumps({"status": "error", "message": "No pude consultar los puntos en este momento."})


async def get_wheel_status(negocio_id: str, sender_phone: str, telefono: Optional[str] = None) -> str:
    phone = _clean_phone(telefono or sender_phone)
    try:
        biz = supabase.table('negocios').select('slug').eq('id', negocio_id).limit(1).execute()
        slug = biz.data[0]['slug'] if biz.data else ""
        cfg = _WHEEL_CONFIG_STORE.get(slug)
        if not cfg:
            try:
                cfg_res = (
                    supabase.table('fidelizacion_config')
                    .select('wheel_config')
                    .eq('negocio_id', negocio_id)
                    .limit(1)
                    .execute()
                )
                persisted = cfg_res.data[0].get('wheel_config') if cfg_res.data else None
                cfg = {**DEFAULT_WHEEL_CONFIG_BACKEND, **persisted} if isinstance(persisted, dict) else DEFAULT_WHEEL_CONFIG_BACKEND
            except Exception:
                cfg = DEFAULT_WHEEL_CONFIG_BACKEND
        today = datetime.now(timezone(timedelta(hours=-5))).strftime("%Y-%m-%d")
        user_today = []
        recent = []
        try:
            spin_res = (
                supabase.table('ruleta_giros')
                .select('*')
                .eq('negocio_id', negocio_id)
                .ilike('cliente_telefono', f'%{phone[-10:]}%')
                .order('created_at', desc=True)
                .limit(50)
                .execute()
            )
            recent = spin_res.data or []
            user_today = [h for h in recent if h.get('fecha_dia') == today]
        except Exception as e:
            logger.warning(f"No se pudo leer ruleta_giros: {e}")
            history = _WHEEL_HISTORY_STORE.get(slug, [])
            recent = [h for h in history if h.get('telefono') == phone]
            user_today = [h for h in recent if h.get('fecha_dia') == today]
        free_used = sum(1 for h in user_today if h.get("modo") == "gratis")
        points_used = sum(1 for h in user_today if h.get("modo") == "puntos")
        extra_free = sum(1 for h in user_today if h.get("modo") == "reintento")
        allow_points = bool(cfg.get("permitir_tiro_puntos", True))
        return json.dumps({
            "status": "success",
            "activa": bool(cfg.get("activo", True)),
            "titulo": cfg.get("titulo"),
            "giros_gratis_restantes_hoy": max(0, int(cfg.get("tiros_gratis_dia", 1)) + extra_free - free_used),
            "permite_girar_con_puntos": allow_points,
            "costo_giro_en_puntos": int(cfg.get("costo_tiro_puntos", 30)),
            "giros_con_puntos_restantes_hoy": max(0, int(cfg.get("max_tiros_puntos_dia", 2)) - points_used) if allow_points else 0,
            "compra_minima_para_usar_cupon": int(cfg.get("compra_minima_cupon", 20000)),
            "vigencia_cupon_horas": int(cfg.get("vigencia_horas", 48)),
            "premios_posibles": [f"{s.get('emoji', '')} {s.get('label')}" for s in cfg.get("segmentos", [])],
            "ultimos_premios_del_cliente": [
                {"premio": h.get("premio_label"), "cupon": h.get("codigo_cupon"), "expira": h.get("expira_en")}
                for h in recent
            ][:5],
            "como_girar": "El cliente gira la ruleta desde la web del restaurante (sección de premios o su perfil).",
        }, ensure_ascii=False)
    except Exception as e:
        logger.error(f"Error get_wheel_status: {e}")
        return json.dumps({"status": "error", "message": "No pude consultar la ruleta en este momento."})


async def get_loyalty_program_info(negocio_id: str) -> str:
    config = _get_loyalty_config(negocio_id)
    thresholds = _level_thresholds(config)
    return json.dumps({
        "status": "success",
        "programa_activo": bool(config.get("activo", True)) if config else True,
        "pesos_por_punto": config.get("pesos_por_punto"),
        "niveles": [
            {"nivel": "BRONCE 🥉", "desde_puntos_acumulados": thresholds["BRONCE"]},
            {"nivel": "PLATA 🥈", "desde_puntos_acumulados": thresholds["PLATA"]},
            {"nivel": "ORO 🥇", "desde_puntos_acumulados": thresholds["ORO"]},
        ],
        "regla_nivel": "El nivel depende de los puntos acumulados históricamente; canjear puntos no baja de nivel.",
        "ruleta": "Hay giros gratis diarios y giros adicionales pagando con puntos. Los premios se entregan como cupón con vigencia limitada.",
        "configuracion_extra": {k: v for k, v in config.items() if k not in ("id", "negocio_id", "created_at", "updated_at")},
    }, ensure_ascii=False, default=str)


async def get_menu_items(negocio_id: str) -> List[Dict]:
    """Helper to fetch all menu items for context or tools"""
    try:
        res = supabase.table('menu_items').select('*').eq('negocio_id', negocio_id).eq('available', True).execute()
        return res.data or []
    except Exception as e:
        logger.error(f"Error fetching menu_items: {e}")
        return []

async def get_customer_name(phone: str) -> Optional[str]:
    try:
        # Remove 'whatsapp:' prefix if present
        clean_phone = phone.replace('whatsapp:', '').strip()
        res = supabase.table('clientes').select('nombre').eq('telefono', clean_phone).execute()
        if res.data and len(res.data) > 0:
            return res.data[0]['nombre']
        return None
    except Exception:
        return None

# --- HISTORY MANAGEMENT ---

async def get_or_create_conversation(negocio_id: str, phone: str) -> str:
    """Get active conversation ID or create new one"""
    try:
        # Check for active conversation
        res = supabase.table('agent_conversations') \
            .select('id') \
            .eq('negocio_id', negocio_id) \
            .eq('phone_number', phone) \
            .eq('status', 'active') \
            .order('last_message_at', desc=True) \
            .limit(1) \
            .execute()
        
        if res.data:
            return res.data[0]['id']
        
        # Create new conversation
        try:
            supabase.table('agent_conversations').insert({
                "negocio_id": negocio_id,
                "phone_number": phone,
                "status": "active"
            }).execute()
        except Exception as e:
            # PGRST204 means success but no return body, which crashes python client sometimes
            if "PGRST204" not in str(e):
                logger.error(f"Error creating conversation: {e}")
        
        # Fetch the ID again to be sure
        res = supabase.table('agent_conversations') \
            .select('id') \
            .eq('negocio_id', negocio_id) \
            .eq('phone_number', phone) \
            .order('created_at', desc=True) \
            .limit(1) \
            .execute()
            
        if res.data:
            return res.data[0]['id']
        return None
    except Exception as e:
        logger.error(f"Error managing conversation: {e}")
        return None

async def save_message(conversation_id: str, direction: str, content: str):
    """Save message to history"""
    try:
        supabase.table('agent_messages').insert({
            "conversation_id": conversation_id,
            "direction": direction, # 'inbound' or 'outbound'
            "content": content,
            "message_type": "text"
        }).execute()
        
        # Update conversation timestamp
        supabase.table('agent_conversations').update({
            "last_message_at": datetime.now(timezone.utc).isoformat()
        }).eq('id', conversation_id).execute()
        
    except Exception as e:
        logger.error(f"Error saving message: {e}")

async def get_recent_messages(conversation_id: str, limit: int = 10) -> List[Dict]:
    """Get recent messages formatted for OpenAI"""
    try:
        res = supabase.table('agent_messages') \
            .select('direction, content') \
            .eq('conversation_id', conversation_id) \
            .order('created_at', desc=True) \
            .limit(limit) \
            .execute()
        
        history = []
        # Reverse to get chronological order
        for msg in reversed(res.data):
            role = "user" if msg['direction'] == 'inbound' else "assistant"
            history.append({"role": role, "content": msg['content']})
            
        return history
    except Exception as e:
        logger.error(f"Error fetching history: {e}")
        return []

ALL_TOOLS = TOOLS + LOYALTY_TOOLS


async def _execute_tool(function_name: str, function_args: Dict[str, Any], negocio_id: str, sender_phone: str) -> str:
    if function_name == "get_menu_categories":
        return await get_menu_categories(negocio_id)
    if function_name == "get_products_by_category":
        return await get_products_by_category(negocio_id, function_args.get("category", ""))
    if function_name == "search_products":
        return await search_products(negocio_id, function_args.get("query", ""))
    if function_name == "register_customer":
        return await register_customer(
            negocio_id,
            function_args.get("nombre"),
            function_args.get("email"),
            function_args.get("telefono") or _clean_phone(sender_phone),
            function_args.get("fecha_nacimiento"),
        )
    if function_name == "create_order":
        return await create_order_ai(negocio_id, function_args)
    if function_name == "save_address":
        return await save_address(negocio_id, sender_phone, function_args)
    if function_name == "get_customer_address":
        return await get_customer_address(negocio_id, sender_phone)
    if function_name == "get_loyalty_status":
        return await get_loyalty_status(negocio_id, sender_phone, function_args.get("telefono"))
    if function_name == "get_wheel_status":
        return await get_wheel_status(negocio_id, sender_phone, function_args.get("telefono"))
    if function_name == "get_loyalty_program_info":
        return await get_loyalty_program_info(negocio_id)
    return json.dumps({"status": "error", "message": f"Herramienta desconocida: {function_name}"})


def _resolve_business(negocio_id: Optional[str] = None) -> Optional[Dict[str, Any]]:
    """Resuelve siempre al único negocio de la aplicación."""
    if negocio_id:
        try:
            biz_res = supabase.table('negocios').select('*').eq('id', negocio_id).limit(1).execute()
            if biz_res.data:
                return biz_res.data[0]
        except Exception as e:
            logger.warning(f"No se pudo buscar negocio por id {negocio_id}: {e}")
    return get_main_business()


def _build_payment_block(biz: Dict[str, Any]) -> str:
    metodos_pago = biz.get('metodos_pago') or {}
    datos_pago = biz.get('datos_pago') or {}
    payment_lines = []
    if metodos_pago.get('efectivo'):
        payment_lines.append("- Efectivo: Pago físico al recibir o en caja.")
    if metodos_pago.get('nequi'):
        nequi_data = datos_pago.get('nequi') or {}
        parts = [f"Número: {nequi_data['numero']}"] if nequi_data.get('numero') else []
        if nequi_data.get('qr_url'):
            parts.append(f"QR: {nequi_data['qr_url']}")
        payment_lines.append(f"- Nequi: {', '.join(parts) if parts else 'Disponible'}")
    if metodos_pago.get('daviplata'):
        davi_data = datos_pago.get('daviplata') or {}
        parts = [f"Número: {davi_data['numero']}"] if davi_data.get('numero') else []
        if davi_data.get('qr_url'):
            parts.append(f"QR: {davi_data['qr_url']}")
        payment_lines.append(f"- Daviplata: {', '.join(parts) if parts else 'Disponible'}")
    if metodos_pago.get('transferencia'):
        transf_data = datos_pago.get('transferencia') or {}
        parts = [f"Banco: {transf_data['banco']}"] if transf_data.get('banco') else []
        if transf_data.get('numero_cuenta'):
            parts.append(f"Cuenta: {transf_data['numero_cuenta']}")
        payment_lines.append(f"- Transferencia: {', '.join(parts) if parts else 'Disponible'}")
    if metodos_pago.get('tarjeta'):
        tarjeta_data = datos_pago.get('tarjeta') or {}
        parts = [f"Link de pago: {tarjeta_data['link_pago']}"] if tarjeta_data.get('link_pago') else []
        if tarjeta_data.get('qr_url'):
            parts.append(f"QR: {tarjeta_data['qr_url']}")
        payment_lines.append(f"- Tarjeta / Datáfono: {', '.join(parts) if parts else 'Disponible'}")
    if metodos_pago.get('link'):
        breb_data = datos_pago.get('link') or {}
        parts = [f"Llave: {breb_data['llave']}"] if breb_data.get('llave') else []
        if breb_data.get('qr_url'):
            parts.append(f"QR: {breb_data['qr_url']}")
        payment_lines.append(f"- Bre-B: {', '.join(parts) if parts else 'Disponible'}")
    return "\n".join(payment_lines) if payment_lines else "- Efectivo"


async def process_agent_message(
    message_body: str,
    sender_phone: str,
    negocio_id: Optional[str] = None,
    channel: str = CHANNEL_WEB,
) -> str:
    """
    Agente unificado del restaurante (arquitectura de un solo negocio).
      - channel == 'web'      -> DeepSeek (motor cerebro principal de la aplicación).
      - channel == 'whatsapp' -> OpenAI (agente de WhatsApp).
    Atiende clientes, toma pedidos, registra clientes y consulta puntos, niveles y ruleta.
    """
    try:
        biz = _resolve_business(negocio_id)
        if not biz:
            return "Lo siento, el restaurante aún no está configurado en el sistema."

        negocio_id = biz['id']
        biz_name = biz.get('nombre') or "Veco's"
        biz_slug = biz.get('slug', '')
        ai_habilitado = biz.get('ai_habilitado', True)
        if not ai_habilitado:
            return "El asistente virtual está desactivado en este momento."

        ai_personalidad = biz.get('ai_personalidad', 'Cálido, cercano, ágil y hospitalario')
        ai_conocimiento = biz.get('ai_conocimiento', '')
        payment_info_block = _build_payment_block(biz)
        frontend_url = os.environ.get("FRONTEND_URL", "http://localhost:5173").rstrip("/")
        menu_link = f"{frontend_url}/{biz_slug}/menu" if biz_slug else frontend_url

        customer_name = await get_customer_name(_clean_phone(sender_phone))
        now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M")

        provider = ai_engine.PROVIDER_OPENAI if channel == CHANNEL_WHATSAPP else ai_engine.PROVIDER_DEEPSEEK

        system_prompt = f"""
Eres el Asistente Inteligente oficial de {biz_name}. Tu objetivo es atender a los clientes con calidez, responder dudas del menú, tomar pedidos, registrar clientes en el programa de fidelización e informar sobre sus puntos, niveles y la ruleta de recompensas.

TU PERSONALIDAD:
{ai_personalidad}

CONOCIMIENTO ESPECIAL SOBRE EL NEGOCIO:
{ai_conocimiento if ai_conocimiento else 'Consulta siempre el menú real con tus herramientas para dar información exacta.'}

MÉTODOS Y DATOS DE PAGO HABILITADOS:
{payment_info_block}
- REGLA DE PAGO: Cuando el cliente seleccione un método de pago digital (Nequi, Daviplata, Transferencia, Tarjeta/Datáfono o Bre-B), proporciónale de inmediato los datos exactos configurados arriba para que pueda realizar el pago y enviar el comprobante.

MANEJO DE UBICACIÓN Y DIRECCIÓN DE ENTREGA (CRÍTICO):
- El cliente puede enviarte su dirección por texto o compartiendo su ubicación GPS ("[UBICACIÓN GPS: lat, lng]").
- Cuando comparta su dirección o GPS, usa 'save_address' para guardarla.
- ANTES de pedir la dirección, usa 'get_customer_address' para verificar si ya tiene una guardada. Si ya tiene, confirma si desea usar esa misma.
- NUNCA vuelvas a pedir la dirección si ya la proporcionó o ya está guardada.

REGISTRO DE CLIENTES, PUNTOS, NIVELES Y RULETA (PRIORIDAD ALTA):
- Si no conoces el nombre del cliente, pregúntaselo amablemente al inicio.
- Si el cliente pregunta por sus puntos, su nivel (Bronce 🥉, Plata 🥈, Oro 🥇) o cuánto le falta para subir de nivel, llama SIEMPRE a 'get_loyalty_status'.
- Si pregunta por la ruleta de premios, sus giros disponibles hoy o cupones ganados, llama SIEMPRE a 'get_wheel_status'.
- Si pregunta cómo funciona el programa de fidelización, niveles o ruleta, llama a 'get_loyalty_program_info'.
- Si el cliente no está registrado, invítalo a unirse para acumular puntos, subir de nivel y girar la ruleta.
- Para registrarlo pide: Nombre completo, Correo electrónico y Fecha de cumpleaños (opcional), y confirma el teléfono ({_clean_phone(sender_phone) or 'su número'}). Una vez tengas Nombre, Email y Teléfono, EJECUTA 'register_customer' antes de confirmar el registro.

REGLAS DE MENÚ Y PEDIDOS:
- NUNCA inventes platos ni precios. Usa 'get_menu_categories', 'get_products_by_category' o 'search_products'.
- Cuando el cliente pida ver el menú, comparte el enlace en una línea independiente (sin Markdown [texto](url)):

{menu_link}

- Al listar productos, agrúpalos por categoría, enuméralos (1, 2, 3...) y muestra el precio con '$' y puntos de miles (ej: $22.000). No incluyas URLs de imágenes.
- CONFIRMA siempre el pedido con el cliente (items, total, dirección y método de pago) antes de llamar a 'create_order'.

REGLAS GENERALES:
- Sé claro, conciso y amable.
- Dirígete al cliente por su nombre si ya lo tienes.
- NUNCA repitas preguntas ya respondidas en el historial.

HOY ES: {now} (UTC)
"""

        # 1. Gestionar historial de conversación
        conversation_id = await get_or_create_conversation(negocio_id, sender_phone)
        if conversation_id:
            await save_message(conversation_id, 'inbound', message_body)

        history_messages = await get_recent_messages(conversation_id, limit=10)

        # Inyectar contexto del cliente (nombre + dirección principal)
        customer_context = ""
        if customer_name:
            customer_context += f"\n- El cliente se llama: {customer_name}"
        try:
            addr_res = supabase.table('clientes_direcciones') \
                .select('*') \
                .eq('negocio_id', negocio_id) \
                .eq('telefono', sender_phone) \
                .eq('es_principal', True) \
                .limit(1) \
                .execute()
            if addr_res.data:
                addr = addr_res.data[0]
                customer_context += f"\n- Dirección guardada del cliente: {addr.get('direccion', '')}"
                if addr.get('latitud') and addr.get('longitud'):
                    customer_context += f" (GPS: {addr['latitud']}, {addr['longitud']})"
        except Exception as addr_err:
            logger.error(f"Error fetching customer address: {addr_err}")

        if customer_context:
            system_prompt += f"\n\nCONTEXTO DEL CLIENTE ACTUAL:{customer_context}\n"

        if not history_messages:
            messages: List[Dict[str, Any]] = [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": message_body},
            ]
        else:
            messages = [{"role": "system", "content": system_prompt}] + history_messages

        # 2. Ciclo de conversación con herramientas (DeepSeek para Web / OpenAI para WhatsApp)
        final_response = ""
        used_provider = provider
        for _ in range(MAX_TOOL_ROUNDS):
            response_message, used_provider = ai_engine.chat(
                messages=messages,
                provider=provider,
                tools=ALL_TOOLS,
            )
            tool_calls = getattr(response_message, "tool_calls", None)
            if not tool_calls:
                final_response = (response_message.content or "").strip()
                break

            messages.append(ai_engine.message_to_dict(response_message))
            for tool_call in tool_calls:
                function_name = tool_call.function.name
                try:
                    function_args = json.loads(tool_call.function.arguments or "{}")
                except Exception:
                    function_args = {}

                logger.info(f"[{used_provider}/{channel}] Tool call: {function_name} args={function_args}")
                function_response = await _execute_tool(function_name, function_args, negocio_id, sender_phone)
                logger.info(f"Tool {function_name} response: {function_response}")

                messages.append({
                    "tool_call_id": tool_call.id,
                    "role": "tool",
                    "name": function_name,
                    "content": function_response,
                })
        else:
            # Si agotó rondas de herramientas, pedir respuesta final sin tools
            final_msg, used_provider = ai_engine.chat(messages=messages, provider=provider)
            final_response = (final_msg.content or "").strip()

        if conversation_id and final_response:
            await save_message(conversation_id, 'outbound', final_response)

        return final_response

    except Exception as e:
        import traceback
        error_msg = f"Error procesando mensaje ({channel}): {e}\n{traceback.format_exc()}"
        logger.error(error_msg)
        with open("agent_errors.log", "a", encoding="utf-8") as f:
            f.write(f"\n--- {datetime.now()} ---\n{error_msg}\n")
        return "Lo siento, tuve un problema procesando tu mensaje. ¿Podrías intentarlo de nuevo?"


async def process_whatsapp_message(message_body: str, sender_phone: str, negocio_id: Optional[str] = None) -> str:
    """Agente conversacional de WhatsApp (usa OpenAI)."""
    return await process_agent_message(message_body, sender_phone, negocio_id, channel=CHANNEL_WHATSAPP)


async def process_web_message(message_body: str, sender_phone: str, negocio_id: Optional[str] = None) -> str:
    """Agente cerebro principal de la aplicación web (usa DeepSeek)."""
    return await process_agent_message(message_body, sender_phone, negocio_id, channel=CHANNEL_WEB)

# --- IMPLEMENTACIÓN DE HERRAMIENTAS ---


async def save_address(negocio_id: str, sender_phone: str, args: dict) -> str:
    """Guarda la dirección del cliente asociada al negocio."""
    try:
        direccion = args.get('direccion', '')
        latitud = args.get('latitud')
        longitud = args.get('longitud')
        
        # Buscar si ya tiene dirección guardada
        existing = supabase.table('clientes_direcciones') \
            .select('*') \
            .eq('negocio_id', negocio_id) \
            .eq('telefono', sender_phone) \
            .execute()
        
        address_data = {
            "negocio_id": negocio_id,
            "telefono": sender_phone,
            "direccion": direccion,
            "latitud": latitud,
            "longitud": longitud,
            "es_principal": True
        }
        
        if existing.data:
            # Actualizar existente
            supabase.table('clientes_direcciones') \
                .update(address_data) \
                .eq('id', existing.data[0]['id']) \
                .execute()
            return json.dumps({"status": "updated", "direccion": direccion})
        else:
            # Crear nueva
            supabase.table('clientes_direcciones').insert(address_data).execute()
            return json.dumps({"status": "saved", "direccion": direccion})
    except Exception as e:
        logger.error(f"Error save_address: {e}")
        return json.dumps({"error": str(e)})

async def get_customer_address(negocio_id: str, sender_phone: str) -> str:
    """Obtiene la dirección guardada del cliente."""
    try:
        res = supabase.table('clientes_direcciones') \
            .select('*') \
            .eq('negocio_id', negocio_id) \
            .eq('telefono', sender_phone) \
            .eq('es_principal', True) \
            .limit(1) \
            .execute()
        
        if res.data:
            addr = res.data[0]
            return json.dumps({
                "found": True,
                "direccion": addr.get('direccion', ''),
                "latitud": addr.get('latitud'),
                "longitud": addr.get('longitud')
            })
        else:
            return json.dumps({"found": False})
    except Exception as e:
        logger.error(f"Error get_customer_address: {e}")
        return json.dumps({"error": str(e)})

async def get_menu_categories(negocio_id: str) -> str:
    try:
        response = supabase.table('menu_items') \
            .select('category') \
            .eq('negocio_id', negocio_id) \
            .eq('available', True) \
            .execute()
        
        categories = list(set([item['category'] for item in response.data]))
        return json.dumps(categories)
    except Exception as e:
        logger.error(f"Error get_menu_categories: {e}")
        return json.dumps({"error": str(e)})

async def get_products_by_category(negocio_id: str, category: str) -> str:
    try:
        response = supabase.table('menu_items') \
            .select('*') \
            .eq('negocio_id', negocio_id) \
            .eq('category', category) \
            .eq('available', True) \
            .execute()
        return json.dumps(response.data)
    except Exception as e:
        logger.error(f"Error get_products_by_category: {e}")
        return json.dumps({"error": str(e)})

async def search_products(negocio_id: str, query: str) -> str:
    try:
        response = supabase.table('menu_items') \
            .select('*') \
            .eq('negocio_id', negocio_id) \
            .ilike('name', f'%{query}%') \
            .eq('available', True) \
            .execute()
        return json.dumps(response.data)
    except Exception as e:
        logger.error(f"Error search_products: {e}")
        return json.dumps({"error": str(e)})

async def create_order_ai(negocio_id: str, args: Dict[str, Any]) -> str:
    try:
        # 0. Fetch Business Data for notifications and credits
        biz_res = supabase.table('negocios').select('*').eq('id', negocio_id).execute()
        if not biz_res.data:
            return json.dumps({"status": "error", "message": "Negocio no encontrado"})
        biz_data = biz_res.data[0]
        business_name = biz_data['nombre']
        business_phone = biz_data.get('whatsapp') or biz_data.get('telefono')
        
        # 1. Calculate Total
        items = args.get('items', [])
        total = sum(item.get('precio', 0) * item.get('cantidad', 1) for item in items)
        
        tipo_ai = args.get('tipo', 'delivery')
        if tipo_ai == 'domicilio': tipo_ai = 'delivery'
        elif tipo_ai == 'llevar': tipo_ai = 'takeaway'
        elif tipo_ai == 'mesa': tipo_ai = 'mesa'
        
        # 2. Insert order
        order_data = {
            "negocio_id": negocio_id,
            "items": items,
            "total": total,
            "cliente_nombre": args.get('cliente_nombre'),
            "cliente_telefono": args.get('cliente_telefono'),
            "tipo": tipo_ai,
            "direccion": args.get('direccion'),
            "metodo_pago": args.get('metodo_pago', 'Efectivo'),
            "estado": "pendiente",
            "created_at": datetime.now(timezone.utc).isoformat()
        }
        
        
        # Generar código de pedido numerico de 6 digitos (solicitado por el usuario)
        # Para asegurar que sea clickeable en WhatsApp
        random_id = random.randint(100000, 999999)
        order_data["numero_secuencial"] = random_id
        logger.debug("order_data: %s", order_data)
        
        # Insertar pedido en base de datos (proyecto de un solo negocio)
        res = supabase.table('pedidos').insert(order_data).execute()
        order_id = res.data[0]['id'] if res.data else "new_order"

        # 3. Enviar notificaciones sólo si el puente de WhatsApp está configurado.
        if is_bridge_configured():
            whatsapp_usados = biz_data.get('whatsapp_usados', 0)
            supabase.table('negocios').update({"whatsapp_usados": whatsapp_usados + 2}).eq("id", negocio_id).execute()

            # 4. Send Notifications using approved template
            # Format date in 12h format (am/pm) as requested (using local time)
            fecha = datetime.now().strftime("%d/%m/%Y, %I:%M %p").lower()
            biz_slug = biz_data.get('slug', '')
            
            # Build cart detail - individual fields for the 19-variable template
            detalle_items = []
            all_tamanos = []
            all_adicionales = []
            all_opciones = []
            product_notes = []
            for idx, item in enumerate(items, 1):
                p_name = item.get('nombre', '?')
                p_qty = item.get('cantidad', 1)
                p_price = item.get('precio', 0)
                line = f"{idx}. {p_name} x{p_qty} (${p_price:,.0f})"
                detalle_items.append(line)
                
                # Process extras into separate categories
                tamanos = item.get('tamanos', [])
                adicionales = item.get('adicionales', [])
                opciones = item.get('opciones', [])
                
                all_tamanos.extend(tamanos)
                all_adicionales.extend(adicionales)
                all_opciones.extend(opciones)
                
                # Also check modificadores for categorized mods
                mods = item.get('modificadores', [])
                for m in mods:
                    if isinstance(m, dict):
                        m_name = m.get('nombre', '')
                        m_cat = (m.get('categoria') or m.get('tipo') or '').lower()
                        m_precio = m.get('precio', 0)
                        m_cant = m.get('cantidad', 1)
                        
                        display = f"{m_cant}x {m_name}" if m_cant > 1 else m_name
                        if m_precio and m_precio > 0:
                            display += f" (+${m_precio:,.0f})"
                            
                        if 'tamañ' in m_cat or 'taman' in m_cat:
                            all_tamanos.append(display)
                        elif 'opci' in m_cat:
                            all_opciones.append(display)
                        else:
                            all_adicionales.append(display)
                    else:
                        all_adicionales.append(str(m))
                
                p_notes = item.get('notas')
                if p_notes and str(p_notes).lower() not in ["no aplica", "ninguna", "", "null", "none"]:
                    product_notes.append(p_notes)
                
            detalle_productos = "\n".join(detalle_items)
            tamanos_str = ", ".join(all_tamanos) if all_tamanos else ""
            adicionales_str = ", ".join(all_adicionales) if all_adicionales else ""
            opciones_str = ", ".join(all_opciones) if all_opciones else ""
            
            # Combine product-level notes (without product name prefix to avoid 'mezcla rara')
            # General notes from 'args.get(notas)' will go to obs_entrega to avoid duplication
            # unless they are explicitly separated, which is handled in server.py
            obs_pedido_list = product_notes.copy()
            obs_pedido = ". ".join(obs_pedido_list) if obs_pedido_list else "Sin observaciones"
            
            # Build business-specific link
            frontend_url = os.environ.get("FRONTEND_URL", "http://localhost:5173").rstrip("/")
            link_negocio = f"{frontend_url}/{biz_slug}" if biz_slug else frontend_url
            
            # Delivery Info
            direccion_val = args.get('direccion', '')
            distancia_val = f"{args.get('distancia', 0)} Km" if args.get('distancia') else ""
            obs_entrega = args.get('notas_entrega', '') or args.get('notas', '') or "Sin observaciones"
            
            # Usar monoespacio para el ID para facilitar la copia en móviles
            display_pedido_id = f"```{order_data.get('numero_secuencial', '000000')}```"
            
            template_kwargs = {
                "negocio_nombre":     business_name,                                          # {{1}}
                "pedido_id":          display_pedido_id,                                      # {{2}} - ID monoespaciado para copiar
                "cliente_nombre":     args.get('cliente_nombre', 'Cliente'),                   # {{3}}
                "cliente_telefono":   args.get('cliente_telefono', 'N/A'),                     # {{4}}
                "detalle_productos":  detalle_productos,                                       # {{5}}
                "tamanos":            tamanos_str,                                             # {{6}}
                "adicionales":        adicionales_str,                                         # {{7}}
                "opciones":           opciones_str,                                            # {{8}}
                "observacion_pedido": obs_pedido,                                              # {{9}}
                "metodo_entrega":     args.get('tipo', 'Domicilio'),                           # {{10}}
                "direccion":          direccion_val,                                            # {{11}}
                "distancia":          distancia_val,                                           # {{12}}
                "observacion_entrega": obs_entrega,                                            # {{13}}
                "metodo_pago":        args.get('metodo_pago', 'Efectivo'),                     # {{14}}
                "subtotal":           f"${total:,.0f}",                                        # {{15}}
                "costo_envio":        "$0",                                                    # {{16}}
                "total":              f"${total:,.0f}",                                        # {{17}}
                "fecha":              fecha,                                                    # {{18}}
                "link_seguimiento":   f"{frontend_url}/{biz_slug}/mis-pedidos"              # {{19}}
            }
            
            client_phone = args.get('cliente_telefono')
            if client_phone:
                send_whatsapp_template(
                    to_number=client_phone,
                    template_key="resumen_pedido",
                    **template_kwargs
                )
                
            if business_phone:
                send_whatsapp_template(
                    to_number=business_phone,
                    template_key="resumen_pedido",
                    **template_kwargs
                )

        return json.dumps({
            "status": "success", 
            "order_id": order_id,
            "message": f"Pedido creado con éxito por un total de ${total:,.0f}."
        })
    except Exception as e:
        logger.error(f"Error create_order_ai: {e}")
        return json.dumps({"status": "error", "message": str(e)})

async def register_customer(negocio_id: str, nombre: str, email: str, telefono: str, fecha_nacimiento: str = None) -> str:
    try:
        # Sanitize phone
        clean_phone = str(telefono).replace('whatsapp:', '').replace('+', '').replace(' ', '').strip()
        
        # Sanitize date
        birth_date = fecha_nacimiento
        import re
        if not birth_date or birth_date.strip() == "":
            birth_date = None
        elif not re.match(r'^\d{4}-\d{2}-\d{2}$', birth_date):
            logger.warning(f"Invalid date format: {birth_date}. Setting to None.")
            birth_date = None
        
        # 1. Update/Insert in 'clientes' (Global)
        try:
            supabase.table('clientes').upsert({
                "telefono": clean_phone,
                "nombre": nombre,
                "email": email
            }, on_conflict='telefono').execute()
        except Exception as e:
            if "PGRST204" not in str(e):
                logger.error(f"Error upserting cliente: {e}")

        # 2. Check existence in 'clientes_puntos' (esquema real: cliente_telefono / cliente_nombre)
        existing_cp = supabase.table('clientes_puntos') \
            .select('id, puntos') \
            .eq('negocio_id', negocio_id) \
            .ilike('cliente_telefono', f'%{clean_phone[-10:]}%') \
            .limit(1) \
            .execute()

        if existing_cp.data:
            supabase.table('clientes_puntos').update({
                "cliente_nombre": nombre,
            }).eq('id', existing_cp.data[0]['id']).execute()
        else:
            config = _get_loyalty_config(negocio_id)
            welcome = max(0, int(config.get('puntos_bienvenida') or 0)) if config.get('activo') else 0
            inserted = supabase.table('clientes_puntos').insert({
                "negocio_id": negocio_id,
                "cliente_telefono": clean_phone[-10:],
                "cliente_nombre": nombre,
                "puntos": welcome,
            }).execute()
            if welcome > 0 and inserted.data:
                try:
                    supabase.table('transacciones_puntos').insert({
                        "negocio_id": negocio_id,
                        "cliente_telefono": clean_phone[-10:],
                        "tipo": "ganado",
                        "puntos": welcome,
                        "monto": 0,
                        "descripcion": f"Puntos de bienvenida ({welcome} pts)",
                    }).execute()
                except Exception as e:
                    logger.warning(f"No se pudo registrar la transacción de bienvenida: {e}")

        return json.dumps({"status": "success", "message": f"¡Excelente! Ya te he registrado como {nombre}. Ahora puedes acumular puntos en tus compras."})
    except Exception as e:
        logger.error(f"Error register_customer: {e}")
        with open("error_log.txt", "a") as f:
            f.write(f"Error register_customer: {str(e)}\n")
        return json.dumps({"status": "error", "message": f"Lo siento, hubo un error al registrarte: {str(e)}"})

async def send_whatsapp_message(to_number: str, body: str):
    """Envía un mensaje de texto por el puente de WhatsApp."""
    return send_whatsapp_bridge(to_number, body)


def send_whatsapp_response(to_number: str, body: str, custom_config: Dict[str, Any] = None):
    """Compatibilidad: envía texto por el puente; custom_config ya no se usa."""
    return send_whatsapp_bridge(to_number, body)


def send_whatsapp_template(to_number: str, template_key: str, custom_config: Dict[str, Any] = None, **kwargs):
    """Construye el texto del mensaje y lo envía por el puente de WhatsApp."""
    body = build_whatsapp_text(template_key, **kwargs)
    if not body:
        logger.warning(f"No se pudo construir el mensaje '{template_key}'")
        return None
    return send_whatsapp_bridge(to_number, body)


# Export for external use
__all__ = ['send_whatsapp_response', 'send_whatsapp_message', 'process_whatsapp_message', 'get_or_create_conversation', 'send_whatsapp_template']
