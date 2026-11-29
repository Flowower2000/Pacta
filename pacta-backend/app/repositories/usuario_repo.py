"""Acceso a la tabla usuario."""

from datetime import datetime, timezone
from typing import Optional

from app.repositories.supabase_client import obtener_cliente, primera_fila

TABLA = "usuario"


def crear_usuario(nombre_usuario: str, wallet: str, auth_id: Optional[str] = None) -> dict:
    fila = {"nombre_usuario": nombre_usuario, "wallet": wallet, "auth_id": auth_id}
    return primera_fila(obtener_cliente().table(TABLA).insert(fila).execute())


def obtener_usuario(id_usuario: str) -> Optional[dict]:
    return _buscar_por("id_usuario", id_usuario)


def obtener_usuario_por_wallet(wallet: str) -> Optional[dict]:
    return _buscar_por("wallet", wallet)


def obtener_usuario_por_auth_id(auth_id: str) -> Optional[dict]:
    return _buscar_por("auth_id", auth_id)


def marcar_wallet_verificada(id_usuario: str) -> Optional[dict]:
    cambios = {"wallet_verificada_en": datetime.now(timezone.utc).isoformat()}
    return primera_fila(obtener_cliente().table(TABLA).update(cambios).eq("id_usuario", id_usuario).execute())


def _buscar_por(columna: str, valor: str) -> Optional[dict]:
    return primera_fila(obtener_cliente().table(TABLA).select("*").eq(columna, valor).limit(1).execute())
