"""Usa os bancos locais RF05 quando o preparador já criou .env.testes."""

import os
from pathlib import Path

from dotenv import dotenv_values
from sqlalchemy.engine import URL


def pytest_configure():
    arquivo = Path(__file__).resolve().parents[1] / ".env.testes"
    if not arquivo.is_file():
        return
    config = dotenv_values(arquivo)
    for variavel, banco in {
        "RF05_PG_TEST_URL": "rf05_test",
        "RF05_PG_PROJECTION_URL": "rf05_test",
        "RF05_PG_PUBLIC_FLOW_URL": "rf05_publicflow",
        "RF05_PG_EMBEDDINGS_URL": "rf05_embeddings_validation_005_20261213",
    }.items():
        url = URL.create(
            "postgresql+psycopg",
            username="rf05",
            password=config["RF05_PG_PASSWORD"],
            host="127.0.0.1",
            port=int(config.get("RF05_PG_PORT", "55434")),
            database=banco,
        )
        os.environ.setdefault(variavel, url.render_as_string(hide_password=False))
