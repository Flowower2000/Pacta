"""Rutas HTTP de mercado."""
from flask import Blueprint, jsonify

from app.adapters.jupiter_adapter import PrecioNoDisponibleError
from app.services.mercado_service import MercadoService

mercado_bp = Blueprint("mercado", __name__, url_prefix="/api/mercado")


@mercado_bp.get("/solana")
def obtener_mercado_solana():
    try:
        datos = MercadoService.obtener_mercado_solana()
    except PrecioNoDisponibleError as error:
        return jsonify({"ok": False, "data": None, "error": str(error)}), 503
    return jsonify({"ok": True, "data": datos, "error": None}), 200
