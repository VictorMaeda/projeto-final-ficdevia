"""Inicializa somente o PostgreSQL descartável das integrações RF05."""

import os
import secrets
import subprocess
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
AMBIENTE = RAIZ / ".env.testes"


def main() -> None:
    if not AMBIENTE.exists():
        with AMBIENTE.open("x", encoding="utf-8") as arquivo:
            AMBIENTE.chmod(0o600)
            arquivo.write(f"RF05_PG_PASSWORD={secrets.token_hex(24)}\nRF05_PG_PORT=55434\n")

    subprocess.run(
        [
            "docker",
            "compose",
            "--env-file",
            str(AMBIENTE),
            "-f",
            "deploy/docker-compose.testes.yml",
            "up",
            "-d",
            "--wait",
        ],
        cwd=RAIZ,
        check=True,
        env={k: v for k, v in os.environ.items() if k not in {"RF05_PG_PASSWORD", "RF05_PG_PORT"}},
    )


if __name__ == "__main__":
    main()
