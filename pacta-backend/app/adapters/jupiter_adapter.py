"""Precio de SOL y swap SOL <-> USDC del Escudo.

Jupiter no tiene liquidez en devnet, así que:
  * el precio real de SOL/USD se lee de Helius (Mainnet, DAS `getAsset` sobre wrapped SOL);
  * el swap se simula: convierte montos con ese precio y el libro mayor se actualiza
    con meta_repo.registrar_conversion_escudo;
  * en modo demo se puede fijar un precio manual para forzar subidas o bajadas.

Variables de entorno:
    HELIUS_API_KEY           clave de Helius
    HELIUS_MAINNET_URL       por defecto https://mainnet.helius-rpc.com
    PERMITIR_PRECIO_MANUAL   "true" para habilitar el precio manual (solo demo; nunca en producción)
"""

import os
import threading
from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import ROUND_FLOOR, Decimal
from typing import Optional

import httpx

WRAPPED_SOL_MINT = "So11111111111111111111111111111111111111112"
HELIUS_MAINNET_URL = "https://mainnet.helius-rpc.com"
LAMPORTS_POR_SOL = 1_000_000_000
MICRO_USDC_POR_USDC = 1_000_000
TIMEOUT_SEGUNDOS = 10.0


class PrecioNoDisponibleError(Exception):
    pass


class PrecioManualDeshabilitadoError(Exception):
    pass


@dataclass(frozen=True)
class CotizacionSol:
    precio_usd: Decimal
    origen: str  # 'helius' | 'manual' (mismos valores que el enum origen_precio)
    obtenida_en: datetime


_precio_manual: Optional[Decimal] = None
_candado = threading.Lock()


def precio_manual_habilitado() -> bool:
    return os.environ.get("PERMITIR_PRECIO_MANUAL", "").lower() == "true"


def fijar_precio_manual(precio_usd: Optional[Decimal]) -> None:
    """Fija (o borra con None) el precio de SOL para la demo. Requiere PERMITIR_PRECIO_MANUAL=true."""
    global _precio_manual
    if not precio_manual_habilitado():
        raise PrecioManualDeshabilitadoError("El precio manual está deshabilitado")
    if precio_usd is not None and Decimal(precio_usd) <= 0:
        raise ValueError("El precio debe ser mayor a 0")
    with _candado:
        _precio_manual = None if precio_usd is None else Decimal(precio_usd)


def obtener_precio_sol() -> CotizacionSol:
    """Precio actual de SOL en USD. Si hay precio manual activo (modo demo), tiene prioridad."""
    ahora = datetime.now(timezone.utc)
    with _candado:
        manual = _precio_manual
    if manual is not None and precio_manual_habilitado():
        return CotizacionSol(precio_usd=manual, origen="manual", obtenida_en=ahora)
    return CotizacionSol(precio_usd=_precio_helius(), origen="helius", obtenida_en=ahora)


def _precio_helius() -> Decimal:
    clave = os.environ.get("HELIUS_API_KEY")
    if not clave:
        raise PrecioNoDisponibleError("Falta HELIUS_API_KEY en el entorno")
    url = os.environ.get("HELIUS_MAINNET_URL", HELIUS_MAINNET_URL)
    cuerpo = {
        "jsonrpc": "2.0",
        "id": "pacta-precio-sol",
        "method": "getAsset",
        "params": {"id": WRAPPED_SOL_MINT, "displayOptions": {"showFungible": True}},
    }
    try:
        respuesta = httpx.post(url, params={"api-key": clave}, json=cuerpo, timeout=TIMEOUT_SEGUNDOS)
        respuesta.raise_for_status()
        precio = respuesta.json()["result"]["token_info"]["price_info"]["price_per_token"]
    except (httpx.HTTPError, KeyError, TypeError, ValueError) as error:
        raise PrecioNoDisponibleError(f"No se pudo leer el precio de SOL en Helius: {error}") from error
    precio_decimal = Decimal(str(precio))
    if precio_decimal <= 0:
        raise PrecioNoDisponibleError("Helius devolvió un precio no positivo")
    return precio_decimal


# -----------------------------------------------------------------------------
# Swap simulado (redondeo hacia abajo: nunca se acredita más de lo que hay)
# -----------------------------------------------------------------------------
def simular_swap_sol_a_usdc(lamports: int, precio_usd: Decimal) -> int:
    """Devuelve los micro-USDC que se obtienen por `lamports` al precio dado."""
    _validar(lamports, precio_usd)
    usdc = Decimal(lamports) / LAMPORTS_POR_SOL * Decimal(precio_usd)
    return int((usdc * MICRO_USDC_POR_USDC).to_integral_value(rounding=ROUND_FLOOR))


def simular_swap_usdc_a_sol(micro_usdc: int, precio_usd: Decimal) -> int:
    """Devuelve los lamports que se obtienen por `micro_usdc` al precio dado."""
    _validar(micro_usdc, precio_usd)
    sol = Decimal(micro_usdc) / MICRO_USDC_POR_USDC / Decimal(precio_usd)
    return int((sol * LAMPORTS_POR_SOL).to_integral_value(rounding=ROUND_FLOOR))


def _validar(monto: int, precio_usd: Decimal) -> None:
    if monto < 0:
        raise ValueError("El monto no puede ser negativo")
    if Decimal(precio_usd) <= 0:
        raise ValueError("El precio debe ser mayor a 0")
