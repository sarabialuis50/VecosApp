# Veco's

Aplicación PWA de un solo local para gestionar el menú, los pedidos, la cocina y la fidelización de **Veco's**.

## Stack

| Capa | Tecnología |
|------|------------|
| Backend | FastAPI (Python 3.10+) |
| Base de datos | Supabase (PostgreSQL) |
| Frontend | React + Vite + Tailwind CSS |
| Tiempo real | WebSockets |
| WhatsApp | Puente Baileys (QR) |
| IA | OpenAI / DeepSeek |
| Pagos | MercadoPago |

## Estructura

```
backend/                 API FastAPI, modelos y lógica de negocio
backend/sql/migrations/  Migraciones SQL de Supabase
backend/tests/           Pruebas automatizadas
frontend/                PWA React
whatsapp-bridge/         Puente local de WhatsApp por QR
```

## Configuración

1. Copia los ejemplos de entorno:

   ```bash
   cp backend/.env.example backend/.env
   cp frontend/.env.example frontend/.env
   ```

2. Completa `backend/.env` (Supabase, `JWT_SECRET`, IA, WhatsApp y pagos).
   `JWT_SECRET` es obligatorio: el backend no arranca sin él.

3. Instala y ejecuta:

   ```bash
   # Backend
   cd backend
   python -m venv venv
   venv\Scripts\activate
   pip install -r requirements.txt
   uvicorn server:app --reload

   # Frontend
   cd frontend
   npm install
   npm run dev
   ```

## Variables importantes

| Variable | Dónde | Uso |
|----------|-------|-----|
| `JWT_SECRET` | backend | Firma de tokens. Obligatoria. |
| `SUPABASE_SERVICE_ROLE_KEY` | backend | Acceso a la base. Nunca en el frontend. |
| `FRONTEND_URL` | backend | Dominio público del frontend. En producción: `https://vecosapp-1.onrender.com`. |
| `CORS_ORIGINS` | backend | Orígenes permitidos, separados por coma. |
| `SUPPORT_EMAIL` | backend | Correo de respaldo para MercadoPago (opcional). |
| `WHATSAPP_BRIDGE_URL` | backend | URL del puente Baileys para enviar mensajes. |
| `WHATSAPP_BRIDGE_TOKEN` | backend + bridge | Autentica el puente de WhatsApp. |
| `MP_WEBHOOK_SECRET` | backend | Valida la firma del webhook de MercadoPago. |

## Puente de WhatsApp (Baileys)

El envío de OTP, resúmenes de pedido y notificaciones de reparto se hace por el
puente de Baileys.

1. Define en el backend:
   ```env
   WHATSAPP_BRIDGE_URL=https://tu-puente.onrender.com
   WHATSAPP_BRIDGE_TOKEN=un_token_largo
   ```
2. En el servicio del puente define:
   ```env
   BACKEND_BRIDGE_URL=https://vecosapp.onrender.com/api/whatsapp/bridge
   WHATSAPP_BRIDGE_TOKEN=el_mismo_token
   ```
3. Abre `https://tu-puente.onrender.com/?token=el_mismo_token` y escanea el QR
   desde WhatsApp → Dispositivos vinculados.

En local: `cd whatsapp-bridge && npm install && npm start` y abre
`http://localhost:3005/?token=...`.

## Login de cliente sin WhatsApp (modo prueba)

Para probar la app sin conectar WhatsApp/Meta, define en el backend:

```env
TEST_CLIENT_PHONES=3001234567,3109876543
TEST_CLIENT_PIN=1234
```

Esos números podrán entrar en `/mi-cuenta` con **celular + PIN**, incluso en producción.
Es un acceso temporal de prueba: elimínalo cuando configures WhatsApp/Meta.

## Seguridad

- No subas archivos `.env` ni claves al repositorio.
- Si una clave se filtró, **rótala** en el proveedor y purga el historial de git.
- El webhook de MercadoPago valida firma cuando el secreto está configurado y el puente exige `X-Bridge-Token`.
- Los endpoints de autenticación y OTP tienen rate limiting.

## Licencia

Uso privado de Veco's.
