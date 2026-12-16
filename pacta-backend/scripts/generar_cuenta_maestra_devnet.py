r"""Genera una Cuenta Maestra (wallet) de prueba para Solana Devnet sin necesitar Solana CLI.

Uso desde la raíz del repositorio:
    .\.venv\Scripts\python.exe pacta-backend\scripts\generar_cuenta_maestra_devnet.py
"""
from solders.keypair import Keypair


def main() -> None:
    par = Keypair()
    print("=== Nueva Cuenta Maestra para Solana Devnet (solo pruebas) ===")
    print(f"Dirección pública (wallet): {par.pubkey()}")
    print(f"TREASURY_PRIVATE_KEY={par}")
    print()
    print("Siguientes pasos:")
    print("1. Pegá la línea TREASURY_PRIVATE_KEY=... en pacta-backend/.env (con USE_MOCK_SOLANA=false).")
    print("2. Pedí SOL de prueba en https://faucet.solana.com/ usando la dirección pública.")
    print("3. No uses esta clave en Mainnet ni la subas a Git.")


if __name__ == "__main__":
    main()
