"""Wrapper legado depreciado para geração de embeddings.

Toda escrita de trechos e embeddings foi centralizada no fluxo canônico RF05
(``engenharia_dados.recuperacao.pipeline_local.indexar_versao`` e
``indexar_acervo_pendente``), preservando proveniência e ``conteudo_sha256``.
"""

from __future__ import annotations

import argparse
import json
import os
import warnings

from dotenv import load_dotenv
from openai import OpenAI
from sqlalchemy.engine import make_url

from engenharia_dados.banco.conexao_dados import (
    abrir_sessao_dados,
    criar_engine_dados,
    criar_fabrica_sessao_dados,
)
from engenharia_dados.configuracao_dados import carregar_configuracao_dados
from engenharia_dados.recuperacao.pipeline_local import (
    indexar_acervo_pendente,
    validar_banco_postgres,
)
from engenharia_dados.recuperacao.provedor_embeddings import ProvedorOpenAIEmbeddings


def gerar_trechos_e_embeddings(
    database_url: str,
    openai_api_key: str,
    *,
    modelo_codigo: str,
    dimensoes: int,
    lote_embeddings: int = 64,
) -> dict[str, object]:
    """Delega para ``indexar_acervo_pendente`` do fluxo canônico RF05."""
    warnings.warn(
        "engenharia_dados.rag.gerar_embeddings está depreciado; "
        "use `python -m engenharia_dados.cli indexar-acervo` ou "
        "`engenharia_dados.recuperacao.pipeline_local.indexar_versao`.",
        DeprecationWarning,
        stacklevel=2,
    )
    database_name = make_url(database_url).database
    if not database_name:
        raise RuntimeError("DATABASE_URL deve informar o nome do banco")
    engine = criar_engine_dados(database_url)
    fabrica = criar_fabrica_sessao_dados(engine)
    provedor = ProvedorOpenAIEmbeddings(
        cliente=OpenAI(api_key=openai_api_key),
        lote_maximo=lote_embeddings,
        max_tentativas=4,
    )
    with abrir_sessao_dados(fabrica) as sessao:
        validar_banco_postgres(sessao, database_name)
        return indexar_acervo_pendente(
            sessao,
            modelo_codigo=modelo_codigo,
            dimensoes=dimensoes,
            provedor=provedor,
        )


def main(argv: list[str] | None = None) -> int:
    load_dotenv()
    config = carregar_configuracao_dados()
    parser = argparse.ArgumentParser(
        description="(Depreciado) Delega para indexar-acervo no fluxo RF05"
    )
    parser.add_argument("--database-url", default=os.getenv("DATABASE_URL") or config.url_banco)
    parser.add_argument("--modelo-codigo", default=config.openai_embedding_model)
    parser.add_argument("--dimensoes", type=int, default=config.openai_embedding_dimensions)
    parser.add_argument("--lote-embeddings", type=int, default=64)
    args = parser.parse_args(argv)

    api_key = os.getenv("OPENAI_API_KEY", "").strip()
    if not api_key and config.openai_api_key is not None:
        api_key = config.openai_api_key.get_secret_value().strip()
    if not api_key:
        raise RuntimeError("OPENAI_API_KEY nao definida no ambiente ou .env.")
    if not args.database_url:
        raise RuntimeError("DATABASE_URL nao definida.")

    res = gerar_trechos_e_embeddings(
        args.database_url,
        api_key,
        modelo_codigo=args.modelo_codigo,
        dimensoes=args.dimensoes,
        lote_embeddings=args.lote_embeddings,
    )
    print(json.dumps(res, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
