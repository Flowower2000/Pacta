-- Agrega 'binance' al enum origen_precio para registrar cotizaciones de Binance en el Escudo.
alter type public.origen_precio add value if not exists 'binance';
