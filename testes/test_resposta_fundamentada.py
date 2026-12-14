import pytest

from engenharia_dados.recuperacao import (
    CandidataRevisao,
    CitacaoRecuperada,
    EstadoRecuperacao,
    EvidenciaRecuperada,
    MotivoRevisao,
    RespostaFundamentada,
    ResultadoRecuperacao,
    construir_resposta_fundamentada,
)


def _resultado_evidencia():
    citacao = CitacaoRecuperada(
        versao_documento_id=1,
        chunk_id="a" * 64,
        elemento_id=2,
        element_anchor="b" * 64,
        ordem_span=0,
    )
    evidencia = EvidenciaRecuperada(
        versao_documento_id=1,
        chunk_id="a" * 64,
        chunk_fingerprint="c" * 64,
        generation_id="d" * 64,
        conteudo="Trecho factual.",
        ordem=0,
        citacoes=(citacao,),
        fonte_autorizada=True,
        fonte_vigente=True,
        fonte_confiavel=True,
    )
    return ResultadoRecuperacao(
        estado=EstadoRecuperacao.EVIDENCIA,
        evidencias=(evidencia,),
        citacoes=(citacao,),
    )


@pytest.mark.parametrize(
    "estado,motivo",
    [
        (EstadoRecuperacao.AUSENCIA, "nenhuma evidência"),
        (EstadoRecuperacao.CONFLITO, "fontes divergentes"),
        (EstadoRecuperacao.NAO_CONFIAVEL, "fonte não confiável"),
    ],
)
def test_estados_sem_evidencia_exigem_revisao(estado, motivo):
    resultado = ResultadoRecuperacao(estado=estado, revisao_necessaria=True, motivo=motivo)
    resposta = construir_resposta_fundamentada("Não é possível concluir.", resultado, limitacoes=("revisar",))
    assert resposta.resultado is resultado
    assert resposta.revisao_necessaria is True
    assert resposta.limitacoes == ("revisar",)


def test_resposta_factual_preserva_evidencias_citacoes_e_proveniencia():
    resultado = _resultado_evidencia()
    resposta = construir_resposta_fundamentada("Resposta apoiada.", resultado)
    assert resposta.revisao_necessaria is False
    assert resposta.resultado.evidencias[0].chunk_id == "a" * 64
    assert resposta.resultado.citacoes[0].element_anchor == "b" * 64


def test_texto_vazio_e_resultado_invalido_sao_rejeitados():
    resultado = _resultado_evidencia()
    with pytest.raises(ValueError):
        construir_resposta_fundamentada(" ", resultado)
    with pytest.raises(TypeError):
        construir_resposta_fundamentada("ok", object())


def test_resposta_fundamentada_nao_permite_revisao_incoerente():
    with pytest.raises(ValueError):
        RespostaFundamentada("ok", _resultado_evidencia(), True)


def test_limitacoes_invalidas_sao_rejeitadas():
    resultado = _resultado_evidencia()
    with pytest.raises(TypeError):
        construir_resposta_fundamentada("ok", resultado, limitacoes=["x"])
    with pytest.raises(ValueError):
        construir_resposta_fundamentada("ok", resultado, limitacoes=("x", "x"))


def test_candidata_sem_evidencia_aceita_nao_fundamenta_resposta():
    citacao = CitacaoRecuperada(1, "a" * 64, 2, "b" * 64, 0)
    candidata = CandidataRevisao(
        1, "a" * 64, "d" * 64, "pendente", (citacao,), MotivoRevisao.VIGENCIA_INDETERMINADA
    )
    resultado = ResultadoRecuperacao(
        EstadoRecuperacao.REVISAO_NECESSARIA,
        candidatas_revisao=(candidata,),
        revisao_necessaria=True,
        motivo="revisar",
    )
    with pytest.raises(ValueError, match="candidatas"):
        construir_resposta_fundamentada("Resposta provisoria", resultado)


def test_resposta_mista_fundamenta_somente_evidencias_aceitas():
    citacao = CitacaoRecuperada(1, "a" * 64, 2, "b" * 64, 0)
    evidencia = EvidenciaRecuperada(
        1, "a" * 64, "c" * 64, "d" * 64, "aceita", 0,
        citacoes=(citacao,), fonte_autorizada=True, fonte_vigente=True, fonte_confiavel=True,
    )
    candidata = CandidataRevisao(
        1, "a" * 64, "e" * 64, "revisar", (citacao,), MotivoRevisao.SERVICOS_INDISPONIVEIS
    )
    resultado = ResultadoRecuperacao(
        EstadoRecuperacao.REVISAO_NECESSARIA,
        evidencias=(evidencia,),
        citacoes=(citacao,),
        candidatas_revisao=(candidata,),
        revisao_necessaria=True,
        motivo="revisar candidata",
    )
    resposta = construir_resposta_fundamentada("Resposta apoiada", resultado)
    assert resposta.revisao_necessaria is True
    assert resposta.resultado.evidencias == (evidencia,)
    assert resposta.resultado.candidatas_revisao == (candidata,)
