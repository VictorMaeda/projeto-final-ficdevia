from hashlib import sha256
from types import SimpleNamespace

import pytest

from engenharia_dados.banco.modelos_chunking import DocumentoChunk
from engenharia_dados.recuperacao import (
    ErroContratoEmbedding,
    ProvedorOpenAIEmbeddings,
    RespostaEmbeddings,
    SolicitacaoEmbedding,
    SolicitacaoEmbeddingTrecho,
    gerar_embeddings_chunks,
    gerar_embeddings_trechos,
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


def _trecho(trecho_id: int, conteudo: str = "texto físico") -> SolicitacaoEmbeddingTrecho:
    return SolicitacaoEmbeddingTrecho(
        trecho_id=trecho_id,
        conteudo=conteudo,
        sha256=sha256(conteudo.encode("utf-8")).hexdigest(),
        versao_segmentacao="rf05-v1",
    )


def test_servico_trechos_preserva_ids_ordem_e_hash():
    trechos = (_trecho(11, "primeiro"), _trecho(12, "segundo"))
    provedor = _FalsoProvedor(((1.0, 2.0), (3.0, 4.0)))
    resultado = gerar_embeddings_trechos(trechos, provedor, modelo_codigo="m", dimensoes=2)
    assert [item.trecho_id for item in resultado] == [11, 12]
    assert [item.sha256 for item in resultado] == [trecho.sha256 for trecho in trechos]
    assert [item.vetor for item in resultado] == [(1.0, 2.0), (3.0, 4.0)]
    assert provedor.solicitacao.textos == ("primeiro", "segundo")


def test_servico_trechos_rejeita_ids_duplicados():
    trecho = _trecho(11)
    with pytest.raises(ErroContratoEmbedding, match="duplicado"):
        gerar_embeddings_trechos((trecho, trecho), _FalsoProvedor(((1.0, 2.0),) * 2), modelo_codigo="m", dimensoes=2)


def test_servico_trechos_rejeita_colecao_vazia():
    with pytest.raises((ValueError, TypeError, ErroContratoEmbedding)):
        gerar_embeddings_trechos((), _FalsoProvedor(((1.0, 2.0),)), modelo_codigo="m", dimensoes=2)


def test_contrato_trecho_rejeita_conteudo_vazio():
    with pytest.raises(ErroContratoEmbedding, match="trecho"):
        SolicitacaoEmbeddingTrecho(11, " ", "rf05-v1")


def test_servico_trechos_rejeita_hash_incompativel():
    trecho = SolicitacaoEmbeddingTrecho(11, "texto", "rf05-v1", "a" * 64)
    with pytest.raises(ErroContratoEmbedding, match="sha256"):
        gerar_embeddings_trechos((trecho,), _FalsoProvedor(((1.0, 2.0),)), modelo_codigo="m", dimensoes=2)


def test_servico_trechos_reutiliza_um_provider_para_trechos_do_mesmo_chunk():
    trechos = (_trecho(11, "parte um"), _trecho(12, "parte dois"))
    provedor = _FalsoProvedor(((1.0, 2.0), (3.0, 4.0)))
    resultado = gerar_embeddings_trechos(trechos, provedor, modelo_codigo="m", dimensoes=2)
    assert len(resultado) == 2
    assert {item.trecho_id for item in resultado} == {11, 12}


@pytest.mark.parametrize(
    "vetores",
    [((1.0, 2.0),), ((1.0,),), ((float("nan"), 2.0),)],
)
def test_servico_trechos_rejeita_respostas_inconsistentes(vetores):
    with pytest.raises((ErroContratoEmbedding, TypeError)):
        gerar_embeddings_trechos((_trecho(11), _trecho(12)), _FalsoProvedor(vetores), modelo_codigo="m", dimensoes=2)


def test_servico_trechos_nao_muta_entradas_e_propagada_falha():
    trecho = _trecho(11)
    original = (trecho.trecho_id, trecho.conteudo, trecho.sha256, trecho.versao_segmentacao)

    class ProvedorFalho:
        def gerar(self, solicitacao):
            raise RuntimeError("provider indisponível")

    with pytest.raises(RuntimeError, match="provider indisponível"):
        gerar_embeddings_trechos((trecho,), ProvedorFalho(), modelo_codigo="m", dimensoes=2)
    assert (trecho.trecho_id, trecho.conteudo, trecho.sha256, trecho.versao_segmentacao) == original


def test_provider_openai_fatia_em_lotes_e_faz_retry():
    chamadas = []

    class EmbeddingsAPI:
        def create(self, **kwargs):
            chamadas.append(list(kwargs["input"]))
            if len(chamadas) == 1:
                raise RuntimeError("falha transitoria")
            return SimpleNamespace(
                data=[
                    SimpleNamespace(index=idx, embedding=[float(idx + 1), 0.5])
                    for idx, _ in enumerate(kwargs["input"])
                ]
            )

    cliente = SimpleNamespace(embeddings=EmbeddingsAPI())
    provedor = ProvedorOpenAIEmbeddings(
        cliente=cliente,
        lote_maximo=2,
        max_tentativas=2,
        espera_base_segundos=0.0,
    )
    resposta = provedor.gerar(SolicitacaoEmbedding(("t1", "t2", "t3"), "modelo-v1", 2))
    assert chamadas == [["t1", "t2"], ["t1", "t2"], ["t3"]]
    assert resposta.vetores == ((1.0, 0.5), (2.0, 0.5), (1.0, 0.5))


def test_provider_openai_nao_faz_retry_em_resposta_invalida():
    chamadas = 0

    class EmbeddingsAPI:
        def create(self, **kwargs):
            nonlocal chamadas
            chamadas += 1
            return SimpleNamespace(data=None)

    provedor = ProvedorOpenAIEmbeddings(
        cliente=SimpleNamespace(embeddings=EmbeddingsAPI()),
        max_tentativas=3,
        espera_base_segundos=0.0,
    )
    with pytest.raises(TypeError, match="sem dados de embeddings"):
        provedor.gerar(SolicitacaoEmbedding(("t1",), "modelo-v1", 2))
    assert chamadas == 1


def test_provider_openai_respeita_limite_de_caracteres_por_lote():
    chamadas = []

    class EmbeddingsAPI:
        def create(self, **kwargs):
            chamadas.append(list(kwargs["input"]))
            return SimpleNamespace(
                data=[
                    SimpleNamespace(index=idx, embedding=[float(idx + 1), 0.5])
                    for idx, _ in enumerate(kwargs["input"])
                ]
            )

    provedor = ProvedorOpenAIEmbeddings(
        cliente=SimpleNamespace(embeddings=EmbeddingsAPI()),
        lote_maximo=64,
        max_chars_lote=10,
    )
    resposta = provedor.gerar(
        SolicitacaoEmbedding(("aaaaaa", "bbbbbb", "cc"), "modelo-v1", 2)
    )
    assert chamadas == [["aaaaaa"], ["bbbbbb", "cc"]]
    assert resposta.vetores == ((1.0, 0.5), (1.0, 0.5), (2.0, 0.5))



