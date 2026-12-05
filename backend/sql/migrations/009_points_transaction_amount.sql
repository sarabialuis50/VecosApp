-- 009_points_transaction_amount.sql
-- Guarda el monto de la compra asociado a una transacción de puntos.

ALTER TABLE public.transacciones_puntos
    ADD COLUMN IF NOT EXISTS monto NUMERIC(14, 2) DEFAULT 0;

GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE public.transacciones_puntos TO service_role;
GRANT SELECT ON TABLE public.transacciones_puntos TO anon, authenticated;

NOTIFY pgrst, 'reload schema';
