"""Testes unitários do cadastro de documentos no acervo e vetorização RF05."""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest
from sqlalchemy.orm import Session

from engenharia_dados.catalogo.cadastro_acervo import (
    DadosCadastroAcervo,
    cadastrar_documento_acervo,
    normalizar_codigo_documento,
    normalizar_servicos,
    vetorizar_versao_acervo,
)
from engenharia_dados.configuracao_dados import ConfiguracaoDados
from engenharia_dados.extracao.validador_entrada import ErroValidacaoEntrada
from engenharia_dados.recuperacao.contratos_embeddings import RespostaEmbeddings


class _StorageMemoria:
    def __init__(self) -> None:
        self.objetos: dict[tuple[str, str], bytes] = {}

    def enviar_se_ausente(self, bucket: str, chave: str, conteudo: bytes, *, sha256_esperado: str):
        self.objetos[(bucket, chave)] = conteudo
        return SimpleNamespace(uri_s3=f"s3://{bucket}/{chave}", sha256=sha256_esperado)


class _ProvedorFalso:
    def gerar(self, solicitacao):
        vetores = tuple((1.0, 0.0) for _ in solicitacao.textos)
        return RespostaEmbeddings(solicitacao.modelo_codigo, solicitacao.dimensoes, vetores)


def test_normalizar_codigo_documento_valida_e_gera_automatico():
    assert normalizar_codigo_documento(" doc 17 ") == "DOC-17"
    gerado = normalizar_codigo_documento("")
    assert gerado.startswith("DOC-")
    assert len(gerado) >= 15
    with pytest.raises(ErroValidacaoEntrada):
        normalizar_codigo_documento("!")


def test_normalizar_servicos_aceita_csv_json_e_deduplica():
    assert normalizar_servicos("sed01, SED02, sed01 ") == ("SED01", "SED02")
    assert normalizar_servicos('["sed03", "outros"]') == ("SED03", "OUTROS")
    assert normalizar_servicos("") == ()


def test_cadastrar_documento_acervo_rejeita_metadados_invalidos():
    sessao = MagicMock(spec=Session)
    storage = _StorageMemoria()
    with pytest.raises(ErroValidacaoEntrada, match="título"):
        cadastrar_documento_acervo(
            sessao,
            storage,
            nome_arquivo="portaria.txt",
            conteudo=b"Conteudo oficial de matricula.",
            dados=DadosCadastroAcervo(titulo="ab"),
        )
    with pytest.raises(ErroValidacaoEntrada, match="URL"):
        cadastrar_documento_acervo(
            sessao,
            storage,
            nome_arquivo="portaria.txt",
            conteudo=b"Conteudo oficial de matricula.",
            dados=DadosCadastroAcervo(titulo="Portaria 2027", url_origem="ftp://invalido"),
        )


def test_cadastrar_documento_acervo_persiste_confiavel_e_extrai_elementos():
    sessao = MagicMock(spec=Session)
    storage = _StorageMemoria()
    fonte_fake = SimpleNamespace(id=7, codigo_documento="DOC17")
    versao_fake = SimpleNamespace(id=42, numero_versao=1, vigente=True, nao_confiavel=False)

    with (
        patch("engenharia_dados.catalogo.cadastro_acervo.RepositorioCatalogo") as repo_cat_cls,
        patch(
            "engenharia_dados.catalogo.cadastro_acervo.RepositorioAcervoEstruturado"
        ) as repo_est_cls,
    ):
        repo_cat = repo_cat_cls.return_value
        repo_cat.upsert_fonte.return_value = fonte_fake
        repo_cat.registrar_versao_documento.return_value = (versao_fake, True)
        repo_est = repo_est_cls.return_value
        repo_est.salvar_elementos_idempotente.return_value = 1

        res = cadastrar_documento_acervo(
            sessao,
            storage,
            nome_arquivo="portaria.txt",
            conteudo="Portaria oficial da SEDUC-MT sobre matricula escolar 2027.".encode("utf-8"),
            dados=DadosCadastroAcervo(
                titulo="Portaria de Matricula 2027",
                codigo_documento="DOC17",
                tipo="Portaria",
                servicos_relacionados=("SED01",),
            ),
            config=ConfiguracaoDados(),
        )

    assert res.codigo_documento == "DOC17"
    assert res.versao_documento_id == 42
    assert res.elementos_gravados == 1
    assert len(storage.objetos) == 1
    kwargs_versao = repo_cat.registrar_versao_documento.call_args.kwargs
    assert kwargs_versao["nao_confiavel"] is False
    sessao.commit.assert_not_called()


def test_vetorizar_versao_acervo_usa_indexar_versao_e_garante_indice():
    sessao = MagicMock(spec=Session)
    cfg = ConfiguracaoDados(
        OPENAI_EMBEDDING_MODEL="modelo-v1",
        OPENAI_EMBEDDING_DIMENSIONS=2,
    )
    with (
        patch(
            "engenharia_dados.catalogo.cadastro_acervo._ambiente_vetorial_pronto",
            return_value=True,
        ),
        patch(
            "engenharia_dados.catalogo.cadastro_acervo.indexar_versao",
            return_value={
                "versao_documento_id": 42,
                "generation_id": "a" * 64,
                "chunks": 2,
                "trechos": 2,
                "embeddings": [
                    {"trecho_id": 1, "status": "inserido"},
                    {"trecho_id": 2, "status": "ja_persistido"},
                ],
            },
        ) as mock_indexar,
        patch("engenharia_dados.catalogo.cadastro_acervo.RepositorioEmbeddings") as repo_emb_cls,
    ):
        resultado = vetorizar_versao_acervo(
            sessao,
            42,
            config=cfg,
            provedor=_ProvedorFalso(),
        )

    assert resultado.status == "indexado"
    assert resultado.chunks == 2
    assert resultado.trechos == 2
    assert resultado.embeddings_inseridos == 1
    assert resultado.embeddings_ja_persistidos == 1
    assert resultado.indice_vetorial == "garantido"
    mock_indexar.assert_called_once()
    repo_emb_cls.return_value.garantir_indice_vetorial.assert_called_once_with(
        modelo_codigo="modelo-v1"
    )


def test_vetorizar_versao_acervo_retorna_pendente_sem_pgvector_ou_erro():
    sessao = MagicMock(spec=Session)
    cfg = ConfiguracaoDados(
        OPENAI_EMBEDDING_MODEL="modelo-v1",
        OPENAI_EMBEDDING_DIMENSIONS=2,
    )
    with patch(
        "engenharia_dados.catalogo.cadastro_acervo._ambiente_vetorial_pronto",
        return_value=False,
    ):
        res_sem_pg = vetorizar_versao_acervo(sessao, 42, config=cfg, provedor=_ProvedorFalso())
    assert res_sem_pg.status == "pendente"
    assert res_sem_pg.motivo

    with (
        patch(
            "engenharia_dados.catalogo.cadastro_acervo._ambiente_vetorial_pronto",
            return_value=True,
        ),
        patch(
            "engenharia_dados.catalogo.cadastro_acervo.indexar_versao",
            side_effect=RuntimeError("OpenAI indisponivel"),
        ),
    ):
        res_erro = vetorizar_versao_acervo(sessao, 42, config=cfg, provedor=_ProvedorFalso())
    assert res_erro.status == "pendente"
    assert "OpenAI indisponivel" in (res_erro.motivo or "")
