"""Utilidades de seguridad compartidas.

Incluye:
- Rate limiting en memoria (por IP y/o clave arbitraria).
- Validación de firma de Twilio para webhooks.
- Autenticación del puente local de WhatsApp.
- Validación de firma de MercadoPago.
- Generación de OTP criptográficamente segura.

Nota: el rate limiting es por proceso. Si se despliega con varios workers,
cada worker mantiene su propio contador (suficiente como primera barrera;
para límites globales se necesita Redis).
"""

import hashlib
import hmac
import logging
import os
import secrets
import time
from collections import defaultdict, deque
from typing import Deque, Dict, Optional

from fastapi import HTTPException, Request

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Rate limiting
# ---------------------------------------------------------------------------

_RATE_BUCKETS: Dict[str, Deque[float]] = defaultdict(deque)
_MAX_BUCKETS = 20_000


def client_ip(request: Request) -> str:
    """Devuelve la IP real del cliente respetando proxies habituales."""
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        return forwarded.split(",")[0].strip()
    real_ip = request.headers.get("x-real-ip")
    if real_ip:
        return real_ip.strip()
    return request.client.host if request.client else "unknown"


def enforce_rate_limit(
    request: Request,
    bucket: str,
    limit: int,
    window_seconds: int,
    identity: Optional[str] = None,
) -> None:
    """Lanza 429 si se supera ``limit`` en ``window_seconds`` para ``identity``.

    ``identity`` permite limitar por teléfono/email además de por IP. Se
    recomienda pasar una identidad normalizada (p. ej. solo dígitos).
    """
    key = f"{bucket}:{identity or client_ip(request)}"
    now = time.monotonic()
    cutoff = now - window_seconds
    queue = _RATE_BUCKETS[key]

    while queue and queue[0] < cutoff:
        queue.popleft()

    if len(queue) >= limit:
        retry_after = max(1, int(window_seconds - (now - queue[0])))
        raise HTTPException(
            status_code=429,
            detail="Demasiadas solicitudes. Intenta de nuevo más tarde.",
            headers={"Retry-After": str(retry_after)},
        )

    queue.append(now)

    # Poda sencilla para evitar crecimiento sin límite.
    if len(_RATE_BUCKETS) > _MAX_BUCKETS:
        for stale_key in [k for k, v in _RATE_BUCKETS.items() if not v]:
            _RATE_BUCKETS.pop(stale_key, None)


def reset_rate_limits() -> None:
    """Solo para tests."""
    _RATE_BUCKETS.clear()


# ---------------------------------------------------------------------------
# OTP
# ---------------------------------------------------------------------------


def generate_otp() -> str:
    """OTP numérico de 6 dígitos usando CSPRNG."""
    return f"{secrets.randbelow(1_000_000):06d}"


def hash_otp(otp: str) -> str:
    """Hash estable para almacenar OTP sin texto plano."""
    return hashlib.sha256(str(otp).strip().encode("utf-8")).hexdigest()


# ---------------------------------------------------------------------------
# Firma de Twilio
# ---------------------------------------------------------------------------


def _public_url(request: Request) -> str:
    """Reconstruye la URL pública teniendo en cuenta proxies."""
    proto = request.headers.get("x-forwarded-proto")
    host = request.headers.get("x-forwarded-host") or request.headers.get("host")
    if proto and host:
        url = f"{proto}://{host}{request.url.path}"
    else:
        url = str(request.url)
    if request.url.query:
        url = f"{url.split('?')[0]}?{request.url.query}"
    return url


def validate_twilio_signature(request: Request, params: dict, auth_token: str) -> bool:
    """Valida ``X-Twilio-Signature``. Devuelve False si falta token o firma."""
    signature = request.headers.get("x-twilio-signature", "")
    if not auth_token or not signature:
        return False
    try:
        from twilio.request_validator import RequestValidator

        validator = RequestValidator(auth_token)
        return bool(validator.validate(_public_url(request), params, signature))
    except Exception as exc:  # pragma: no cover - defensivo
        logger.warning("No se pudo validar la firma de Twilio: %s", exc)
        return False


# ---------------------------------------------------------------------------
# Puente local de WhatsApp
# ---------------------------------------------------------------------------


def require_bridge_token(request: Request) -> None:
    """Exige ``X-Bridge-Token`` cuando ``WHATSAPP_BRIDGE_TOKEN`` está definido.

    Si la variable no existe se registra un aviso y se permite el paso para no
    romper instalaciones locales; en producción debe configurarse siempre.
    """
    expected = (os.environ.get("WHATSAPP_BRIDGE_TOKEN") or "").strip()
    if not expected:
        logger.warning(
            "WHATSAPP_BRIDGE_TOKEN no configurado: el endpoint /whatsapp/bridge "
            "acepta peticiones sin autenticar."
        )
        return

    provided = (request.headers.get("x-bridge-token") or "").strip()
    if not hmac.compare_digest(provided, expected):
        raise HTTPException(status_code=401, detail="Token de puente inválido")


# ---------------------------------------------------------------------------
# Firma de MercadoPago
# ---------------------------------------------------------------------------


def validate_mercadopago_signature(request: Request, data: dict) -> bool:
    """Valida la cabecera ``x-signature`` de MercadoPago si hay secreto.

    Si ``MP_WEBHOOK_SECRET`` no está configurado devuelve True (modo
    compatible) y registra un aviso. Formato esperado:
    ``ts=...,v1=<hmac_sha256>`` y manifest
    ``id:<data.id>;request-id:<x-request-id>;ts:<ts>;``.
    """
    secret = (os.environ.get("MP_WEBHOOK_SECRET") or "").strip()
    if not secret:
        logger.warning(
            "MP_WEBHOOK_SECRET no configurado: no se valida la firma del "
            "webhook de MercadoPago."
        )
        return True

    header = (request.headers.get("x-signature") or "").strip()
    request_id = (request.headers.get("x-request-id") or "").strip()
    if not header:
        return False

    parts = {}
    for chunk in header.split(","):
        if "=" in chunk:
            name, value = chunk.split("=", 1)
            parts[name.strip()] = value.strip()

    timestamp = parts.get("ts")
    received = parts.get("v1")
    data_id = str((data or {}).get("data", {}).get("id") or "")
    if not timestamp or not received:
        return False

    manifest = f"id:{data_id};request-id:{request_id};ts:{timestamp};"
    expected = hmac.new(
        secret.encode("utf-8"), manifest.encode("utf-8"), hashlib.sha256
    ).hexdigest()
    return hmac.compare_digest(expected, received)
