-- 007_loyalty_compat.sql
-- Compatibilidad del módulo de fidelidad con el esquema real de Veco's.

ALTER TABLE public.fidelizacion_config
    ADD COLUMN IF NOT EXISTS pesos_por_punto NUMERIC DEFAULT 0,
    ADD COLUMN IF NOT EXISTS valor_punto_descuento NUMERIC DEFAULT 100,
    ADD COLUMN IF NOT EXISTS puntos_minimo_canje INT DEFAULT 100,
    ADD COLUMN IF NOT EXISTS puntos_bienvenida INT DEFAULT 10;

UPDATE public.fidelizacion_config
SET
    pesos_por_punto = CASE
        WHEN puntos_por_peso > 0 AND puntos_por_peso < 1 THEN 1 / puntos_por_peso
        WHEN puntos_por_peso > 0 THEN puntos_por_peso
        ELSE COALESCE(pesos_por_punto, 0)
    END,
    puntos_bienvenida = COALESCE(bienvenida_puntos, puntos_bienvenida, 10)
WHERE pesos_por_punto IS NULL
   OR pesos_por_punto < 1
   OR puntos_bienvenida IS NULL;

-- Permisos para los roles que usan la API.
GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE public.fidelizacion_config TO service_role;
GRANT SELECT ON TABLE public.fidelizacion_config TO anon, authenticated;
GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE public.clientes_puntos TO service_role;
GRANT SELECT ON TABLE public.clientes_puntos TO anon, authenticated;
GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE public.transacciones_puntos TO service_role;
GRANT SELECT ON TABLE public.transacciones_puntos TO anon, authenticated;

NOTIFY pgrst, 'reload schema';
