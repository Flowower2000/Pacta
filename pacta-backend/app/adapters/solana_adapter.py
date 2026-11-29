"""Conexión con Solana: verificación de aportes, firmas de no repudio y envíos desde la Cuenta Maestra.

Variables de entorno:
    SOLANA_RPC_URL               RPC de Solana (por defecto devnet)
    CUENTA_MAESTRA_PRIVATE_KEY   clave de la Cuenta Maestra: base58 o arreglo JSON de 64 bytes
    USDC_MINT                    mint de USDC (por defecto el USDC de Circle en devnet)
"""

import base64
import json
import os
from dataclasses import dataclass
from functools import lru_cache
from typing import Optional, Union

from solana.rpc.api import Client
from solana.rpc.commitment import Confirmed, Finalized
from solana.rpc.types import TxOpts
from solders.keypair import Keypair
from solders.message import Message
from solders.pubkey import Pubkey
from solders.signature import Signature
from solders.system_program import TransferParams, transfer
from solders.transaction import Transaction
from spl.token.constants import TOKEN_PROGRAM_ID
from spl.token.instructions import (
    TransferCheckedParams,
    create_idempotent_associated_token_account,
    get_associated_token_address,
    transfer_checked,
)

RPC_DEVNET = "https://api.devnet.solana.com"
USDC_MINT_DEVNET = "4zMMC9srt5Ri5X14GAgXhaHii3GnPAEERYPJgZJDncDU"
USDC_DECIMALES = 6
SYSTEM_PROGRAM = "11111111111111111111111111111111"


class SolanaError(Exception):
    pass


class TransaccionNoEncontradaError(SolanaError):
    """El hash no existe o todavía no alcanzó el nivel de confirmación pedido; conviene reintentar."""


class TransaccionInvalidaError(SolanaError):
    """La transacción existe pero no sirve como aporte (falló, otro origen/destino, monto insuficiente)."""


@dataclass(frozen=True)
class TransferenciaVerificada:
    hash_transaccion: str
    origen: str
    destino: str
    lamports: int
    slot: int
    fecha_bloque: Optional[int]


@lru_cache(maxsize=1)
def obtener_cliente() -> Client:
    return Client(os.environ.get("SOLANA_RPC_URL", RPC_DEVNET), commitment=Confirmed)


@lru_cache(maxsize=1)
def cargar_cuenta_maestra() -> Keypair:
    clave = os.environ.get("CUENTA_MAESTRA_PRIVATE_KEY", "").strip()
    if not clave:
        raise SolanaError("Falta CUENTA_MAESTRA_PRIVATE_KEY en el entorno")
    if clave.startswith("["):
        return Keypair.from_bytes(bytes(json.loads(clave)))
    return Keypair.from_base58_string(clave)


def direccion_cuenta_maestra() -> str:
    return str(cargar_cuenta_maestra().pubkey())


def mint_usdc() -> Pubkey:
    return Pubkey.from_string(os.environ.get("USDC_MINT", USDC_MINT_DEVNET))


def es_wallet_valida(wallet: str) -> bool:
    """True si es una dirección de wallet de Solana (clave pública sobre la curva ed25519)."""
    try:
        return Pubkey.from_string(wallet).is_on_curve()
    except (ValueError, TypeError):
        return False


# -----------------------------------------------------------------------------
# Verificación de aportes
# -----------------------------------------------------------------------------
def verificar_transferencia_sol(
    hash_transaccion: str,
    wallet_origen: str,
    wallet_destino: Optional[str] = None,
    lamports_minimos: int = 1,
    confirmacion=Finalized,
) -> TransferenciaVerificada:
    """Comprueba on-chain que `hash_transaccion` es una transferencia de SOL exitosa
    de `wallet_origen` hacia `wallet_destino` (por defecto, la Cuenta Maestra).

    El monto devuelto es el leído de la blockchain y es el que debe acreditarse.
    La unicidad del hash la garantiza la tabla pago.
    """
    destino = wallet_destino or direccion_cuenta_maestra()
    try:
        firma = Signature.from_string(hash_transaccion)
    except ValueError as error:
        raise TransaccionInvalidaError("hash_transaccion con formato inválido") from error

    respuesta = obtener_cliente().get_transaction(
        firma, encoding="jsonParsed", commitment=confirmacion, max_supported_transaction_version=0
    )
    if respuesta.value is None:
        raise TransaccionNoEncontradaError(f"Transacción {hash_transaccion} no encontrada o sin confirmar")

    datos = json.loads(respuesta.to_json())["result"]
    meta = datos.get("meta") or {}
    if meta.get("err") is not None:
        raise TransaccionInvalidaError(f"La transacción falló on-chain: {meta['err']}")

    lamports = sum(
        int(info["lamports"])
        for info in _transferencias_sistema(datos)
        if info.get("source") == wallet_origen and info.get("destination") == destino
    )
    if lamports == 0:
        raise TransaccionInvalidaError(
            "La transacción no transfiere SOL desde la wallet del usuario a la Cuenta Maestra"
        )
    if lamports < lamports_minimos:
        raise TransaccionInvalidaError(f"Monto insuficiente: {lamports} < {lamports_minimos} lamports")

    return TransferenciaVerificada(
        hash_transaccion=hash_transaccion,
        origen=wallet_origen,
        destino=destino,
        lamports=lamports,
        slot=datos["slot"],
        fecha_bloque=datos.get("blockTime"),
    )


def _transferencias_sistema(datos: dict) -> list[dict]:
    instrucciones = list(datos["transaction"]["message"]["instructions"])
    for interna in (datos.get("meta") or {}).get("innerInstructions") or []:
        instrucciones.extend(interna.get("instructions", []))
    return [
        ix["parsed"]["info"]
        for ix in instrucciones
        if ix.get("programId") == SYSTEM_PROGRAM
        and isinstance(ix.get("parsed"), dict)
        and ix["parsed"].get("type") == "transfer"
    ]


# -----------------------------------------------------------------------------
# Firmas de no repudio (Art. 1.1, 1.3 y 2.2)
# -----------------------------------------------------------------------------
def mensaje_verificacion_wallet(id_usuario: str, nonce: str) -> str:
    """Texto que la wallet firma al registrarse para probar que es suya (Art. 1.1)."""
    return f"Pacta: verifico que soy duena de esta wallet.\nusuario: {id_usuario}\nnonce: {nonce}"


def mensaje_voto(id_extraccion: str, id_usuario: str, voto: str, fecha_iso: str) -> str:
    """Texto canónico que el miembro firma al votar; queda guardado como comprobante de no repudio."""
    return (
        "Pacta: voto de extraccion.\n"
        f"extraccion: {id_extraccion}\nusuario: {id_usuario}\nvoto: {voto}\nfecha: {fecha_iso}"
    )


def verificar_firma(wallet: str, mensaje: Union[str, bytes], firma: str) -> bool:
    """Verifica una firma ed25519 hecha con `signMessage` de la wallet. Acepta la firma en base58 o base64."""
    try:
        clave_publica = Pubkey.from_string(wallet)
        firma_obj = _decodificar_firma(firma)
    except (ValueError, TypeError):
        return False
    datos = mensaje.encode("utf-8") if isinstance(mensaje, str) else mensaje
    return firma_obj.verify(clave_publica, datos)


def _decodificar_firma(firma: str) -> Signature:
    try:
        return Signature.from_string(firma)
    except ValueError:
        crudo = base64.b64decode(firma, validate=True)
        if len(crudo) != Signature.LENGTH:
            raise ValueError("La firma debe tener 64 bytes")
        return Signature.from_bytes(crudo)


# -----------------------------------------------------------------------------
# Envíos desde la Cuenta Maestra
# -----------------------------------------------------------------------------
def enviar_sol(wallet_destino: str, lamports: int) -> str:
    """Transfiere SOL desde la Cuenta Maestra y espera la confirmación. Devuelve el hash."""
    if lamports <= 0:
        raise ValueError("lamports debe ser mayor a 0")
    maestra = cargar_cuenta_maestra()
    instruccion = transfer(
        TransferParams(from_pubkey=maestra.pubkey(), to_pubkey=Pubkey.from_string(wallet_destino), lamports=lamports)
    )
    return _firmar_y_enviar([instruccion])


def enviar_usdc(wallet_destino: str, micro_usdc: int) -> str:
    """Transfiere USDC desde la Cuenta Maestra; crea la cuenta de token del destino si no existe."""
    if micro_usdc <= 0:
        raise ValueError("micro_usdc debe ser mayor a 0")
    maestra = cargar_cuenta_maestra()
    mint = mint_usdc()
    destino = Pubkey.from_string(wallet_destino)
    instrucciones = [
        create_idempotent_associated_token_account(payer=maestra.pubkey(), owner=destino, mint=mint),
        transfer_checked(
            TransferCheckedParams(
                program_id=TOKEN_PROGRAM_ID,
                source=get_associated_token_address(maestra.pubkey(), mint),
                mint=mint,
                dest=get_associated_token_address(destino, mint),
                owner=maestra.pubkey(),
                amount=micro_usdc,
                decimals=USDC_DECIMALES,
            )
        ),
    ]
    return _firmar_y_enviar(instrucciones)


def saldo_sol_cuenta_maestra() -> int:
    return obtener_cliente().get_balance(cargar_cuenta_maestra().pubkey()).value


def saldo_usdc_cuenta_maestra() -> int:
    cuenta = get_associated_token_address(cargar_cuenta_maestra().pubkey(), mint_usdc())
    respuesta = obtener_cliente().get_token_account_balance(cuenta)
    return int(respuesta.value.amount)


def _firmar_y_enviar(instrucciones: list) -> str:
    cliente = obtener_cliente()
    maestra = cargar_cuenta_maestra()
    blockhash = cliente.get_latest_blockhash().value.blockhash
    transaccion = Transaction(
        [maestra], Message.new_with_blockhash(instrucciones, maestra.pubkey(), blockhash), blockhash
    )
    firma = cliente.send_transaction(transaccion, opts=TxOpts(preflight_commitment=Confirmed)).value
    cliente.confirm_transaction(firma, commitment=Confirmed)
    return str(firma)
