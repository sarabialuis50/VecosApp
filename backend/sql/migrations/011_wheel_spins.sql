-- 011_wheel_spins.sql
-- Historial persistente de giros de la ruleta para respetar topes diarios.

CREATE TABLE IF NOT EXISTS public.ruleta_giros (
    id TEXT PRIMARY KEY,
    negocio_id UUID NOT NULL REFERENCES public.negocios(id) ON DELETE CASCADE,
    cliente_telefono TEXT,
    cliente_nombre TEXT,
    segmento_id INTEGER,
    segmento_index INTEGER,
    premio_label TEXT,
    premio_emoji TEXT,
    premio_tipo TEXT,
    premio_valor INTEGER DEFAULT 0,
    regalo_detalle TEXT,
    codigo_cupon TEXT,
    modo TEXT,
    puntos_usados INTEGER DEFAULT 0,
    puntos_pendientes INTEGER DEFAULT 0,
    compra_minima NUMERIC DEFAULT 0,
    expira_en TIMESTAMPTZ,
    fecha_dia TEXT NOT NULL,
    created_at TIMESTAMPTZ DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_ruleta_giros_negocio_dia
    ON public.ruleta_giros (negocio_id, fecha_dia, created_at DESC);

CREATE INDEX IF NOT EXISTS idx_ruleta_giros_cliente
    ON public.ruleta_giros (negocio_id, cliente_telefono, fecha_dia);

GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE public.ruleta_giros TO service_role;
GRANT SELECT ON TABLE public.ruleta_giros TO anon, authenticated;

NOTIFY pgrst, 'reload schema';
