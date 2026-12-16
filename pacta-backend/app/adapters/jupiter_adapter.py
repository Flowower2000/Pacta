"""Precio de SOL, datos de mercado (Binance) y swap SOL <-> USDC del Escudo.

  * Precio SOL/USD: Binance (SOLUSDT) como fuente principal; si falla, Pyth Hermes como respaldo.
  * Datos de mercado (ticker 24h, historial 7d y velas 1h): Binance API pública sin clave.
  * Swap: simulado. Convierte montos con ese precio y el libro mayor se actualiza
    con meta_repo.registrar_conversion_escudo.
  * Modo demo: se puede fijar un precio manual para forzar subidas o bajadas.

Uso:
    obtener_jupiter_adapter().obtener_precio_sol()
    obtener_jupiter_adapter().obtener_mercado_solana()

Variables de entorno:
    BINANCE_API_URL          por defecto https://data-api.binance.vision/api/v3
    BINANCE_SYMBOL           por defecto SOLUSDT
    PYTH_HERMES_URL          por defecto https://hermes.pyth.network
    PYTH_API_KEY             opcional; se envía como "Authorization: Bearer <clave>"
    PERMITIR_PRECIO_MANUAL   "true" para habilitar el precio manual (solo demo; nunca en producción)
"""

import os
import threading
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import ROUND_FLOOR, Decimal
from functools import lru_cache
from typing import Optional

import httpx

BINANCE_API_URL = "https://data-api.binance.vision/api/v3"
BINANCE_SYMBOL = "SOLUSDT"
PYTH_HERMES_URL = "https://hermes.pyth.network"
PYTH_FEED_SOL_USD = "ef0d8b6fda2ceba41da15d4095d1da392a0d2f8ed0c6c7bc0f4cfac8c280b56d"
PYTH_ANTIGUEDAD_MAXIMA_SEGUNDOS = 120
LAMPORTS_POR_SOL = 1_000_000_000
MICRO_USDC_POR_USDC = 1_000_000
TIMEOUT_SEGUNDOS = 10.0
MERCADO_CACHE_SEGUNDOS = 30.0
DIAS_SEMANA = ("Lun", "Mar", "Mié", "Jue", "Vie", "Sáb", "Dom")


class PrecioNoDisponibleError(Exception):
    pass


class PrecioManualDeshabilitadoError(Exception):
    pass


@dataclass(frozen=True)
class CotizacionSol:
    precio_usd: Decimal
    origen: str  # 'binance' | 'pyth' | 'manual' (mismos valores que el enum origen_precio)
    obtenida_en: datetime


class JupiterAdapter:
    """Precio y mercado de SOL (Binance) y swap del Escudo. En el MVP el swap es simulado;
    la interfaz queda lista para enchufar un swap real (Jupiter u otro) sin cambiar a quien lo usa.
    """

    def __init__(self):
        self._precio_manual: Optional[Decimal] = None
        self._mercado_cache: Optional[dict] = None
        self._mercado_cache_expira: float = 0.0
        self._candado = threading.Lock()

    @staticmethod
    def precio_manual_habilitado() -> bool:
        return os.environ.get("PERMITIR_PRECIO_MANUAL", "").lower() == "true"

    def fijar_precio_manual(self, precio_usd: Optional[Decimal]) -> None:
        """Fija (o borra con None) el precio de SOL para la demo. Requiere PERMITIR_PRECIO_MANUAL=true."""
        if not self.precio_manual_habilitado():
            raise PrecioManualDeshabilitadoError("El precio manual está deshabilitado")
        if precio_usd is not None and Decimal(precio_usd) <= 0:
            raise ValueError("El precio debe ser mayor a 0")
        with self._candado:
            self._precio_manual = None if precio_usd is None else Decimal(precio_usd)

    def obtener_precio_sol(self) -> CotizacionSol:
        """Precio actual de SOL en USD: manual (si está activo), Binance o, si falla, Pyth."""
        ahora = datetime.now(timezone.utc)
        with self._candado:
            manual = self._precio_manual
        if manual is not None and self.precio_manual_habilitado():
            return CotizacionSol(precio_usd=manual, origen="manual", obtenida_en=ahora)
        errores = []
        for origen, consultar in (("binance", _precio_binance), ("pyth", _precio_pyth)):
            try:
                return CotizacionSol(precio_usd=_positivo(consultar()), origen=origen, obtenida_en=ahora)
            except (httpx.HTTPError, KeyError, IndexError, TypeError, ValueError, PrecioNoDisponibleError) as error:
                errores.append(f"{origen}: {error}")
        raise PrecioNoDisponibleError("No se pudo obtener el precio de SOL (" + "; ".join(errores) + ")")

    def obtener_mercado_solana(self) -> dict:
        """Devuelve ticker 24h, historial semanal y velas 1h de SOL/USDT desde Binance (caché 30 s)."""
        ahora = time.monotonic()
        with self._candado:
            if self._mercado_cache is not None and ahora < self._mercado_cache_expira:
                return self._mercado_cache

        try:
            datos = _mercado_binance()
        except (httpx.HTTPError, KeyError, IndexError, TypeError, ValueError, PrecioNoDisponibleError) as error:
            raise PrecioNoDisponibleError(f"No se pudo obtener el mercado de SOL desde Binance ({error})") from error

        with self._candado:
            self._mercado_cache = datos
            self._mercado_cache_expira = time.monotonic() + MERCADO_CACHE_SEGUNDOS
        return datos

    @staticmethod
    def simular_swap_sol_a_usdc(lamports: int, precio_usd: Decimal) -> int:
        """Devuelve los micro-USDC que se obtienen por `lamports` al precio dado (redondeo hacia abajo)."""
        _validar(lamports, precio_usd)
        usdc = Decimal(lamports) / LAMPORTS_POR_SOL * Decimal(precio_usd)
        return int((usdc * MICRO_USDC_POR_USDC).to_integral_value(rounding=ROUND_FLOOR))

    @staticmethod
    def simular_swap_usdc_a_sol(micro_usdc: int, precio_usd: Decimal) -> int:
        """Devuelve los lamports que se obtienen por `micro_usdc` al precio dado (redondeo hacia abajo)."""
        _validar(micro_usdc, precio_usd)
        sol = Decimal(micro_usdc) / MICRO_USDC_POR_USDC / Decimal(precio_usd)
        return int((sol * LAMPORTS_POR_SOL).to_integral_value(rounding=ROUND_FLOOR))


@lru_cache(maxsize=1)
def obtener_jupiter_adapter() -> JupiterAdapter:
    """Instancia única: el precio manual y el caché de mercado viven en ella."""
    return JupiterAdapter()


def _binance_base_url() -> str:
    return os.environ.get("BINANCE_API_URL", BINANCE_API_URL).rstrip("/")


def _binance_symbol() -> str:
    return os.environ.get("BINANCE_SYMBOL", BINANCE_SYMBOL).strip().upper() or BINANCE_SYMBOL


def _precio_binance() -> Decimal:
    url = f"{_binance_base_url()}/ticker/price"
    respuesta = httpx.get(url, params={"symbol": _binance_symbol()}, timeout=TIMEOUT_SEGUNDOS)
    respuesta.raise_for_status()
    return Decimal(str(respuesta.json()["price"]))


def _mercado_binance() -> dict:
    base = _binance_base_url()
    symbol = _binance_symbol()

    with httpx.Client(timeout=TIMEOUT_SEGUNDOS) as cliente:
        ticker_resp = cliente.get(f"{base}/ticker/24hr", params={"symbol": symbol})
        ticker_resp.raise_for_status()
        ticker = ticker_resp.json()

        velas_1h_resp = cliente.get(
            f"{base}/klines", params={"symbol": symbol, "interval": "1h", "limit": 12}
        )
        velas_1h_resp.raise_for_status()
        velas_1h = velas_1h_resp.json()

        velas_1d_resp = cliente.get(
            f"{base}/klines", params={"symbol": symbol, "interval": "1d", "limit": 7}
        )
        velas_1d_resp.raise_for_status()
        velas_1d = velas_1d_resp.json()

    precio = float(_positivo(Decimal(str(ticker["lastPrice"]))))
    cambio_24h = round(float(ticker["priceChangePercent"]), 2)
    maximo_24h = round(float(ticker["highPrice"]), 2)
    minimo_24h = round(float(ticker["lowPrice"]), 2)
    volumen_24h = round(float(ticker["quoteVolume"]), 2)

    velas_solana = []
    for kline in velas_1h:
        apertura = round(float(kline[1]), 2)
        maximo = round(float(kline[2]), 2)
        minimo = round(float(kline[3]), 2)
        cierre = round(float(kline[4]), 2)
        volumen = round(float(kline[5]), 2)
        hora = datetime.fromtimestamp(int(kline[0]) / 1000, tz=timezone.utc).strftime("%H:00")
        velas_solana.append(
            {
                "hora": hora,
                "apertura": apertura,
                "cierre": cierre,
                "maximo": maximo,
                "minimo": minimo,
                "tipo": "alza" if cierre >= apertura else "baja",
                "vol": volumen,
            }
        )

    historial_precios = []
    for kline in velas_1d:
        dt = datetime.fromtimestamp(int(kline[0]) / 1000, tz=timezone.utc)
        historial_precios.append(
            {
                "dia": DIAS_SEMANA[dt.weekday()],
                "precio": round(float(kline[4]), 2),
            }
        )

    return {
        "fuente": "binance",
        "simbolo": symbol,
        "solana": {
            "nombre": "Solana",
            "simbolo": "SOL",
            "precio": round(precio, 2),
            "cambio_24h": cambio_24h,
            "maximo_24h": maximo_24h,
            "minimo_24h": minimo_24h,
            "volumen_24h": volumen_24h,
        },
        "historial_precios": historial_precios,
        "velas_solana": velas_solana,
    }


def _precio_pyth() -> Decimal:
    url = os.environ.get("PYTH_HERMES_URL", PYTH_HERMES_URL).rstrip("/") + "/v2/updates/price/latest"
    clave = os.environ.get("PYTH_API_KEY")
    encabezados = {"Authorization": f"Bearer {clave}"} if clave else {}
    respuesta = httpx.get(
        url,
        params={"ids[]": PYTH_FEED_SOL_USD, "parsed": "true"},
        headers=encabezados,
        timeout=TIMEOUT_SEGUNDOS,
    )
    respuesta.raise_for_status()
    precio = respuesta.json()["parsed"][0]["price"]
    antiguedad = time.time() - int(precio["publish_time"])
    if antiguedad > PYTH_ANTIGUEDAD_MAXIMA_SEGUNDOS:
        raise PrecioNoDisponibleError(f"precio de Pyth desactualizado ({int(antiguedad)} s)")
    return Decimal(precio["price"]).scaleb(int(precio["expo"]))


def _positivo(precio: Decimal) -> Decimal:
    if precio <= 0:
        raise PrecioNoDisponibleError("precio no positivo")
    return precio


def _validar(monto: int, precio_usd: Decimal) -> None:
    if monto < 0:
        raise ValueError("El monto no puede ser negativo")
    if Decimal(precio_usd) <= 0:
        raise ValueError("El precio debe ser mayor a 0")
