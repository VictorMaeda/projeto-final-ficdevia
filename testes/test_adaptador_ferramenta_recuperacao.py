import pytest

from engenharia_dados.agentes import ErroFerramenta, ResultadoFerramenta, StatusFerramenta
from engenharia_dados.recuperacao import (
    CitacaoRecuperada,
    EstadoRecuperacao,
    EvidenciaRecuperada,
    adaptar_resultado_ferramenta_recuperacao,
)


def _citacao():
    return CitacaoRecuperada(1, "a" * 64, 2, "b" * 64, 0)


def _evidencia():
    return EvidenciaRecuperada(
        1, "a" * 64, "c" * 64, "d" * 64, "conteudo", 0,
        citacoes=(_citacao(),), fonte_autorizada=True, fonte_vigente=True, fonte_confiavel=True,
    )


def test_sucesso_preserva_evidencias_citacoes_ordem_e_metadados():
    evidencia = _evidencia()
    resultado = ResultadoFerramenta(StatusFerramenta.SUCESSO, evidencias=(evidencia,), citacoes=evidencia.citacoes, metadados={"x": {"n": 1}})
    convertido = adaptar_resultado_ferramenta_recuperacao(resultado)
    assert convertido.estado is EstadoRecuperacao.EVIDENCIA
    assert convertido.evidencias == (evidencia,)
    assert convertido.citacoes == evidencia.citacoes
    assert convertido.detalhes == {"x": {"n": 1}}
    assert convertido.detalhes is not resultado.metadados


def test_sucesso_sem_evidencia_vira_ausencia_explicita():
    convertido = adaptar_resultado_ferramenta_recuperacao(ResultadoFerramenta(StatusFerramenta.SUCESSO))
    assert convertido.estado is EstadoRecuperacao.AUSENCIA
    assert convertido.revisao_necessaria is True
    assert convertido.motivo == "ferramenta_sem_evidencia"


def test_sucesso_sem_evidencia_nao_pode_conter_citacao():
    with pytest.raises(ValueError):
        adaptar_resultado_ferramenta_recuperacao(ResultadoFerramenta(StatusFerramenta.SUCESSO, citacoes=(_citacao(),)))


@pytest.mark.parametrize(
    ("status", "estado"),
    [(StatusFerramenta.FALHA, EstadoRecuperacao.NAO_CONFIAVEL), (StatusFerramenta.REVISAO_HUMANA, EstadoRecuperacao.CONFLITO)],
)
def test_falha_e_revisao_preservam_motivo_sem_expor_evidencias(status, estado):
    erro = ErroFerramenta("E1", "revisar", recuperavel=True, detalhes={"causa": "x"})
    convertido = adaptar_resultado_ferramenta_recuperacao(ResultadoFerramenta(status, erro=erro))
    assert convertido.estado is estado
    assert convertido.revisao_necessaria is True
    assert convertido.motivo == "revisar"
    assert convertido.detalhes["erro_codigo"] == "E1"


def test_tipos_incompativeis_sao_rejeitados():
    with pytest.raises(TypeError):
        adaptar_resultado_ferramenta_recuperacao(ResultadoFerramenta(StatusFerramenta.SUCESSO, evidencias=(object(),)))
    with pytest.raises(TypeError):
        adaptar_resultado_ferramenta_recuperacao(ResultadoFerramenta(StatusFerramenta.SUCESSO, citacoes=(object(),)))


def test_metadados_nao_podem_colidir_com_campos_reservados_de_erro():
    erro = ErroFerramenta("E1", "revisar")
    resultado = ResultadoFerramenta(StatusFerramenta.FALHA, erro=erro, metadados={"erro_codigo": "origem"})
    with pytest.raises(ValueError, match="colidem"):
        adaptar_resultado_ferramenta_recuperacao(resultado)


def test_citacao_sem_evidencia_correspondente_e_rejeitada():
    evidencia = _evidencia()
    outra = CitacaoRecuperada(1, "e" * 64, 2, "f" * 64, 0)
    with pytest.raises(ValueError):
        adaptar_resultado_ferramenta_recuperacao(ResultadoFerramenta(StatusFerramenta.SUCESSO, evidencias=(evidencia,), citacoes=(outra,)))


def test_entrada_mutavel_nao_e_compartilhada():
    metadados = {"nested": {"ok": True}}
    resultado = ResultadoFerramenta(StatusFerramenta.SUCESSO, metadados=metadados)
    convertido = adaptar_resultado_ferramenta_recuperacao(resultado)
    metadados["nested"]["ok"] = False
    assert convertido.detalhes["nested"]["ok"] is True
