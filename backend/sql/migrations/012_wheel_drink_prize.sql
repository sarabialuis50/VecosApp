-- 012_wheel_drink_prize.sql
-- Reemplaza el premio "Domicilio Gratis" por "Bebida del día gratis" en configuraciones ya guardadas.

UPDATE public.fidelizacion_config
SET wheel_config = jsonb_set(
    jsonb_set(
        wheel_config,
        '{segmentos}',
        COALESCE(
            (
                SELECT jsonb_agg(
                    CASE
                        WHEN seg->>'tipo' = 'domicilio_gratis' THEN
                            seg || jsonb_build_object(
                                'label', 'Bebida del día gratis',
                                'emoji', '🥤',
                                'tipo', 'producto',
                                'valor', 0,
                                'color', '#14B8A6',
                                'textColor', '#FFFFFF',
                                'costo_aprox', 'Bajo-medio',
                                'costo_unitario', 3000
                            )
                        ELSE seg
                    END
                )
                FROM jsonb_array_elements(wheel_config->'segmentos') AS seg
            ),
            '[]'::jsonb
        )
    ),
    '{version}',
    '"vecos_wheel_v5"'
)
WHERE wheel_config IS NOT NULL
  AND jsonb_typeof(wheel_config->'segmentos') = 'array'
  AND wheel_config->'segmentos' @> '[{"tipo":"domicilio_gratis"}]';

NOTIFY pgrst, 'reload schema';
