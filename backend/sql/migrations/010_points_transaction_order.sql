-- 010_points_transaction_order.sql
-- Idempotencia estricta de los puntos acreditados por pedido.

ALTER TABLE public.transacciones_puntos
    ADD COLUMN IF NOT EXISTS pedido_id TEXT;

CREATE UNIQUE INDEX IF NOT EXISTS idx_transacciones_puntos_pedido
    ON public.transacciones_puntos (negocio_id, pedido_id)
    WHERE pedido_id IS NOT NULL;

GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE public.transacciones_puntos TO service_role;
GRANT SELECT ON TABLE public.transacciones_puntos TO anon, authenticated;

NOTIFY pgrst, 'reload schema';
