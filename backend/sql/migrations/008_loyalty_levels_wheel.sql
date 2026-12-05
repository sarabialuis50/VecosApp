-- 008_loyalty_levels_wheel.sql
-- Niveles de fidelidad y persistencia de la configuración de la ruleta.

ALTER TABLE public.fidelizacion_config
    ADD COLUMN IF NOT EXISTS nivel_bronce_min INT DEFAULT 0,
    ADD COLUMN IF NOT EXISTS nivel_plata_min INT DEFAULT 300,
    ADD COLUMN IF NOT EXISTS nivel_oro_min INT DEFAULT 1000,
    ADD COLUMN IF NOT EXISTS wheel_config JSONB;

UPDATE public.fidelizacion_config
SET
    nivel_bronce_min = COALESCE(nivel_bronce_min, 0),
    nivel_plata_min = COALESCE(nivel_plata_min, 300),
    nivel_oro_min = COALESCE(nivel_oro_min, 1000);

GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE public.fidelizacion_config TO service_role;
GRANT SELECT ON TABLE public.fidelizacion_config TO anon, authenticated;

NOTIFY pgrst, 'reload schema';
