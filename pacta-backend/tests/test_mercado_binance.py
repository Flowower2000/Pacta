import unittest
from decimal import Decimal
from unittest.mock import patch

from app import create_app
from app.adapters.jupiter_adapter import JupiterAdapter, PrecioNoDisponibleError


class BinanceMarketTests(unittest.TestCase):
    def test_obtener_precio_sol_uses_binance_as_primary_source(self):
        adapter = JupiterAdapter()
        with (
            patch("app.adapters.jupiter_adapter._precio_binance", return_value=Decimal("142.55")) as binance,
            patch("app.adapters.jupiter_adapter._precio_pyth") as pyth,
        ):
            cotizacion = adapter.obtener_precio_sol()

        self.assertEqual(cotizacion.precio_usd, Decimal("142.55"))
        self.assertEqual(cotizacion.origen, "binance")
        binance.assert_called_once()
        pyth.assert_not_called()

    def test_obtener_precio_sol_falls_back_to_pyth_when_binance_fails(self):
        adapter = JupiterAdapter()
        with (
            patch("app.adapters.jupiter_adapter._precio_binance", side_effect=PrecioNoDisponibleError("down")),
            patch("app.adapters.jupiter_adapter._precio_pyth", return_value=Decimal("140.10")),
        ):
            cotizacion = adapter.obtener_precio_sol()

        self.assertEqual(cotizacion.precio_usd, Decimal("140.10"))
        self.assertEqual(cotizacion.origen, "pyth")

    def test_mercado_solana_endpoint_returns_binance_payload(self):
        payload = {
            "fuente": "binance",
            "simbolo": "SOLUSDT",
            "solana": {
                "nombre": "Solana",
                "simbolo": "SOL",
                "precio": 150.25,
                "cambio_24h": -2.15,
                "maximo_24h": 155.0,
                "minimo_24h": 148.0,
                "volumen_24h": 420_000_000.0,
            },
            "historial_precios": [{"dia": "Lun", "precio": 150.25}],
            "velas_solana": [
                {
                    "hora": "10:00",
                    "apertura": 149.0,
                    "cierre": 150.25,
                    "maximo": 151.0,
                    "minimo": 148.5,
                    "tipo": "alza",
                    "vol": 1200.0,
                }
            ],
        }
        client = create_app().test_client()
        with patch(
            "app.routes.mercado_routes.MercadoService.obtener_mercado_solana",
            return_value=payload,
        ):
            response = client.get("/api/mercado/solana")

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json["ok"])
        self.assertEqual(response.json["data"]["fuente"], "binance")
        self.assertEqual(response.json["data"]["solana"]["precio"], 150.25)

    def test_mercado_solana_endpoint_returns_503_on_upstream_error(self):
        client = create_app().test_client()
        with patch(
            "app.routes.mercado_routes.MercadoService.obtener_mercado_solana",
            side_effect=PrecioNoDisponibleError("Binance no disponible"),
        ):
            response = client.get("/api/mercado/solana")

        self.assertEqual(response.status_code, 503)
        self.assertFalse(response.json["ok"])


if __name__ == "__main__":
    unittest.main()
