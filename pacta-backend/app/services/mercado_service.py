"""Servicio de datos de mercado de Solana."""
from app.adapters.jupiter_adapter import obtener_jupiter_adapter


class MercadoService:
    @staticmethod
    def obtener_mercado_solana() -> dict:
        return obtener_jupiter_adapter().obtener_mercado_solana()
