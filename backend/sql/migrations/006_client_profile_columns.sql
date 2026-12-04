-- 006_client_profile_columns.sql
-- Compatibilidad del perfil de cliente con el esquema real de Veco's.

ALTER TABLE public.clientes
    ADD COLUMN IF NOT EXISTS pin_hash TEXT,
    ADD COLUMN IF NOT EXISTS avatar_url TEXT,
    ADD COLUMN IF NOT EXISTS recovery_method TEXT,
    ADD COLUMN IF NOT EXISTS pin_hint TEXT,
    ADD COLUMN IF NOT EXISTS security_question TEXT,
    ADD COLUMN IF NOT EXISTS security_answer TEXT,
    ADD COLUMN IF NOT EXISTS updated_at TIMESTAMP WITH TIME ZONE DEFAULT now();
