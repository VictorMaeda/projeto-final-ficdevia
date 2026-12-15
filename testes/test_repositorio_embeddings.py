from unittest.mock import MagicMock

import pytest
from sqlalchemy.orm import Session

from engenharia_dados.recuperacao import (
    EmbeddingConflitante,
    EmbeddingLegadoNaoVerificado,
    EmbeddingTrecho,
    ErroPersistenciaEmbedding,
    HashEmbeddingIncompativel,
    ModeloEmbeddingNaoEncontrado,
    RepositorioEmbeddings,
    SolicitacaoEmbeddingTrecho,
    TrechoEmbeddingNaoEncontrado,
)


def _embedding(trecho_id: int = 11, hash_: str = "a" * 64) -> EmbeddingTrecho:
    return EmbeddingTrecho(trecho_id, hash_, "modelo-v1", 2, (1.0, 2.0))


def _sessao(*, existente=None, trecho_hash="a" * 64, dimensoes=2):
    sessao = MagicMock(spec=Session)
    sessao.scalar.side_effect = [trecho_hash, dimensoes]
    resultado = MagicMock()
    resultado.mappings.return_value.one_or_none.return_value = existente

    def executar(statement, params):
        if "SELECT dimensoes, conteudo_sha256" in statement.text:
            return resultado
        return MagicMock()

    sessao.execute.side_effect = executar
    return sessao


def test_persiste_embedding_e_nao_controla_transacao():
    sessao = _sessao()
    resultado = RepositorioEmbeddings(sessao).persistir((_embedding(),))
    assert resultado.inseridos == (11,)
    assert resultado.ja_persistidos == ()
    sessao.commit.assert_not_called()
    sessao.rollback.assert_not_called()
    sessao.flush.assert_not_called()
    insert = next(call for call in sessao.execute.call_args_list if "INSERT INTO" in call.args[0].text)
    assert insert.args[1]["conteudo_sha256"] == "a" * 64


def test_reexecucao_com_mesmo_hash_e_idempotente():
    sessao = _sessao(existente={"dimensoes": 2, "conteudo_sha256": "a" * 64})
    resultado = RepositorioEmbeddings(sessao).persistir((_embedding(),))
    assert resultado.ja_persistidos == (11,)
    assert not any("INSERT INTO" in call.args[0].text for call in sessao.execute.call_args_list)


def test_resultado_preserva_ordem_do_lote_misto():
    sessao = MagicMock(spec=Session)
    sessao.scalar.side_effect = ["a" * 64, 2, "a" * 64, 2]
    existente = MagicMock()
    existente.mappings.return_value.one_or_none.return_value = {
        "dimensoes": 2,
        "conteudo_sha256": "a" * 64,
    }
    vazio = MagicMock()
    vazio.mappings.return_value.one_or_none.return_value = None
    sessao.execute.side_effect = [existente, vazio, MagicMock()]
    resultado = RepositorioEmbeddings(sessao).persistir((_embedding(11), _embedding(12)))
    assert [(item.trecho_id, item.status) for item in resultado.resultados] == [
        (11, "ja_persistido"),
        (12, "inserido"),
    ]


def test_rejeita_hash_diferente_e_legado():
    sessao = _sessao(existente={"dimensoes": 2, "conteudo_sha256": "b" * 64})
    with pytest.raises(EmbeddingConflitante):
        RepositorioEmbeddings(sessao).persistir((_embedding(),))
    sessao = _sessao(existente={"dimensoes": 2, "conteudo_sha256": None})
    with pytest.raises(EmbeddingLegadoNaoVerificado):
        RepositorioEmbeddings(sessao).persistir((_embedding(),))


@pytest.mark.parametrize(
    "trecho_hash,dimensoes,erro",
    [(None, 2, TrechoEmbeddingNaoEncontrado), ("b" * 64, 2, HashEmbeddingIncompativel), ("a" * 64, 3, ModeloEmbeddingNaoEncontrado)],
)
def test_rejeita_trecho_hash_ou_modelo_incompativel(trecho_hash, dimensoes, erro):
    with pytest.raises(erro):
        RepositorioEmbeddings(_sessao(trecho_hash=trecho_hash, dimensoes=dimensoes)).persistir((_embedding(),))


def test_rejeita_ids_duplicados_no_lote():
    sessao = _sessao()
    with pytest.raises(ErroPersistenciaEmbedding, match="duplicado"):
        RepositorioEmbeddings(sessao).persistir((_embedding(), _embedding()))
    sessao.scalar.assert_not_called()


def test_garantir_modelo_insere_quando_ausente_e_valida_dimensao():
    sessao = MagicMock(spec=Session)
    sessao.scalar.return_value = None
    RepositorioEmbeddings(sessao).garantir_modelo(modelo_codigo="modelo-v1", dimensoes=2)
    sessao.execute.assert_called_once()
    sessao.commit.assert_not_called()

    sessao_incompativel = MagicMock(spec=Session)
    sessao_incompativel.scalar.return_value = 3
    with pytest.raises(ModeloEmbeddingNaoEncontrado):
        RepositorioEmbeddings(sessao_incompativel).garantir_modelo(
            modelo_codigo="modelo-v1", dimensoes=2
        )


def test_filtrar_pendentes_ignora_trechos_ja_persistidos_com_mesmo_hash():
    sessao = MagicMock(spec=Session)
    resultado = MagicMock()
    resultado.mappings.return_value = [
        {"trecho_id": 11, "dimensoes": 2, "conteudo_sha256": "a" * 64}
    ]
    sessao.execute.return_value = resultado

    s1 = SolicitacaoEmbeddingTrecho(11, "texto 1", versao_segmentacao="rf05-v1", sha256="a" * 64)
    s2 = SolicitacaoEmbeddingTrecho(12, "texto 2", versao_segmentacao="rf05-v1", sha256="b" * 64)
    pendentes = RepositorioEmbeddings(sessao).filtrar_pendentes(
        (s1, s2), modelo_codigo="modelo-v1", dimensoes=2
    )
    assert pendentes == (s2,)


def test_garantir_indice_vetorial_chama_procedure_oficial():
    sessao = MagicMock(spec=Session)
    RepositorioEmbeddings(sessao).garantir_indice_vetorial(modelo_codigo="modelo-v1")
    sessao.execute.assert_called_once()
    call_sql, call_params = sessao.execute.call_args.args
    assert "CALL public.criar_indice_embedding(:modelo_codigo)" in call_sql.text
    assert call_params == {"modelo_codigo": "modelo-v1"}
    sessao.commit.assert_not_called()


