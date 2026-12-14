import pytest

from engenharia_dados.configuracao_dados import ConfiguracaoDados


def test_configuracao_local_define_embeddings_sem_credenciais() -> None:
    configuracao = ConfiguracaoDados()

    assert configuracao.ambiente == "desenvolvimento"
    assert configuracao.openai_embedding_model == "text-embedding-3-small"
    assert configuracao.openai_embedding_dimensions == 1536


def test_configuracao_producao_rejeita_destino_local() -> None:
    with pytest.raises(ValueError, match="DATABASE_URL PostgreSQL"):
        ConfiguracaoDados(ambiente="producao", url_banco="sqlite:///./local.db")


def test_configuracao_producao_rejeita_silo_sem_https() -> None:
    with pytest.raises(ValueError, match="SILO_ENDPOINT HTTPS"):
        ConfiguracaoDados(
            ambiente="producao",
            url_banco="postgresql+psycopg://app:senha@db:5432/seduc",
            silo_endpoint="http://silo:9000",
            silo_access_key="producao-access",
            silo_secret_key="producao-secret",
        )


def test_configuracao_producao_aceita_silo_externo() -> None:
    configuracao = ConfiguracaoDados(
        ambiente="producao",
        url_banco="postgresql+psycopg://app:senha@db:5432/seduc",
        silo_endpoint="https://silo.exemplo.seguranca",
        silo_access_key="producao-access",
        silo_secret_key="producao-secret",
    )

    assert configuracao.ambiente == "producao"
    assert configuracao.silo_endpoint.startswith("https://")
