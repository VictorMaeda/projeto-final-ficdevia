from types import SimpleNamespace

import pytest

from engenharia_dados.banco.modelos_chunking import DocumentoChunk
from engenharia_dados.recuperacao import (
    ErroContratoEmbedding,
    ProvedorOpenAIEmbeddings,
    RespostaEmbeddings,
    SolicitacaoEmbedding,
    gerar_embeddings_chunks,
)


def _chunk(conteudo: str, ordem: int) -> DocumentoChunk:
    return DocumentoChunk(
        geracao_id=1,
        versao_documento_id=1,
        chunk_id=f"{ordem + 1:064x}",
        chunk_fingerprint="a" * 64,
        conteudo_indexavel=conteudo,
        conteudo_hash="b" * 64,
        config_hash="c" * 64,
        ordem_apresentacao=ordem,
        metadados={},
    )


class _FalsoProvedor:
    def __init__(self, vetores):
        self.vetores = vetores
        self.solicitacao = None

    def gerar(self, solicitacao):
        self.solicitacao = solicitacao
        return RespostaEmbeddings(solicitacao.modelo_codigo, solicitacao.dimensoes, self.vetores)


def test_servico_preserva_ordem_conteudo_e_identidade_dos_chunks():
    chunks = (_chunk("primeiro", 0), _chunk("segundo", 1))
    provedor = _FalsoProvedor(((1.0, 2.0), (3.0, 4.0)))
    resultado = gerar_embeddings_chunks(chunks, provedor, modelo_codigo="modelo-v1", dimensoes=2)
    assert [item.chunk for item in resultado] == list(chunks)
    assert [item.vetor for item in resultado] == [(1.0, 2.0), (3.0, 4.0)]
    assert provedor.solicitacao.textos == ("primeiro", "segundo")
    assert provedor.solicitacao.modelo_codigo == "modelo-v1"
    assert provedor.solicitacao.dimensoes == 2


@pytest.mark.parametrize("chunks", [(), (_chunk(" ", 0),)])
def test_servico_rejeita_colecao_vazia_ou_conteudo_invalido(chunks):
    with pytest.raises((ValueError, TypeError)):
        gerar_embeddings_chunks(chunks, _FalsoProvedor(((1.0, 2.0),)), modelo_codigo="m", dimensoes=2)


def test_servico_rejeita_resposta_incompativel():
    class ProvedorInvalido:
        def gerar(self, solicitacao):
            return RespostaEmbeddings(solicitacao.modelo_codigo, solicitacao.dimensoes, ((1.0,),))

    with pytest.raises((ErroContratoEmbedding, TypeError)):
        gerar_embeddings_chunks((_chunk("texto", 0),), ProvedorInvalido(), modelo_codigo="m", dimensoes=2)


def test_servico_rejeita_quantidade_e_valores_nao_finitos():
    class ProvedorInvalido:
        def __init__(self, vetores):
            self.vetores = vetores

        def gerar(self, solicitacao):
            return SimpleNamespace(
                modelo_codigo=solicitacao.modelo_codigo,
                dimensoes=solicitacao.dimensoes,
                vetores=self.vetores,
            )

    with pytest.raises((ErroContratoEmbedding, TypeError)):
        gerar_embeddings_chunks(
            (_chunk("um", 0), _chunk("dois", 1)),
            ProvedorInvalido(((1.0, 2.0),)),
            modelo_codigo="m",
            dimensoes=2,
        )
    with pytest.raises((ErroContratoEmbedding, TypeError)):
        gerar_embeddings_chunks(
            (_chunk("um", 0),),
            ProvedorInvalido(((float("nan"), 2.0),)),
            modelo_codigo="m",
            dimensoes=2,
        )


def test_servico_nao_muta_chunks_e_propaga_falha_do_provider():
    chunk = _chunk("texto", 0)
    antes = (chunk.conteudo_indexavel, chunk.metadados.copy())

    class ProvedorFalho:
        def gerar(self, solicitacao):
            raise RuntimeError("provider indisponivel")

    with pytest.raises(RuntimeError, match="provider indisponivel"):
        gerar_embeddings_chunks((chunk,), ProvedorFalho(), modelo_codigo="m", dimensoes=2)
    assert (chunk.conteudo_indexavel, chunk.metadados) == antes


def test_provider_openai_valida_ordem_e_resposta_sem_rede():
    class Cliente:
        class embeddings:
            @staticmethod
            def create(**kwargs):
                assert kwargs["model"] == "modelo-v1"
                assert kwargs["dimensions"] == 2
                return SimpleNamespace(
                    data=[
                        SimpleNamespace(index=1, embedding=[3.0, 4.0]),
                        SimpleNamespace(index=0, embedding=[1.0, 2.0]),
                    ]
                )

    resposta = ProvedorOpenAIEmbeddings(cliente=Cliente()).gerar(
        SolicitacaoEmbedding(("a", "b"), "modelo-v1", 2)
    )
    assert resposta.vetores == ((1.0, 2.0), (3.0, 4.0))
