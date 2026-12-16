r"""Verifica la conexión real de Pactá con Solana Devnet y Binance.

Uso desde la raíz del repositorio:
    .\.venv\Scripts\python.exe pacta-backend\scripts\verificar_conexion.py
"""
import sys
from pathlib import Path

BACKEND_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_ROOT))

from dotenv import load_dotenv

load_dotenv(BACKEND_ROOT / ".env")

from app.adapters.jupiter_adapter import obtener_jupiter_adapter
from app.adapters.solana_adapter import MockSolanaAdapter, obtener_solana_adapter


def main() -> None:
    print("1) Verificando Binance (SOL/USDT)...")
    mercado = obtener_jupiter_adapter().obtener_mercado_solana()
    sol = mercado["solana"]
    print(
        f"   OK Binance -> SOL=${sol['precio']} | 24h={sol['cambio_24h']}% "
        f"| velas={len(mercado['velas_solana'])} | historial={len(mercado['historial_precios'])}"
    )

    print("2) Verificando Solana...")
    solana = obtener_solana_adapter()
    if isinstance(solana, MockSolanaAdapter):
        print("   AVISO: USE_MOCK_SOLANA=true (modo simulado). Poné USE_MOCK_SOLANA=false en pacta-backend/.env para conectar a Devnet.")
        return

    direccion = solana.direccion_cuenta_maestra()
    saldo_lamports = solana.saldo_sol_cuenta_maestra()
    saldo_sol = saldo_lamports / 1_000_000_000
    print(f"   OK Solana RPC ({solana._rpc_url})")
    print(f"   Cuenta Maestra: {direccion}")
    print(f"   Saldo SOL:      {saldo_sol:.9f} SOL ({saldo_lamports} lamports)")
    if saldo_lamports == 0:
        print("   Tip: pedí SOL de prueba en https://faucet.solana.com/ para esta dirección.")


if __name__ == "__main__":
    main()
