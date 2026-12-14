import pytest

from engenharia_dados.agentes import (
    ComposicaoRecuperacaoTextual,
    ResultadoFerramenta,
    StatusFerramenta,
)
from engenharia_dados.recuperacao import (
    CandidataRevisao,
    CitacaoRecuperada,
    EstadoRecuperacao,
    EvidenciaRecuperada,
    MotivoRevisao,
    PonteConsultaTextual,
    RespostaEmbeddings,
    ResultadoRecuperacao,
)


class ProvedorTeste:
    def __init__(self):
        self.chamadas = 0

    def gerar(self, solicitacao):
        self.chamadas += 1
        return RespostaEmbeddings(solicitacao.modelo_codigo, solicitacao.dimensoes, ((1.0, 2.0),))


class ExecutorTeste:
    def __init__(self, resultado):
        self.resultado = resultado
        self.chamadas = 0

    def executar(self, solicitacao):
        self.chamadas += 1
        return self.resultado


def _citacao():
    return CitacaoRecuperada(1, "a" * 64, 1, "b" * 64, 0)


def _evidencia():
    return EvidenciaRecuperada(
        1, "a" * 64, "c" * 64, "d" * 64, "conteudo", 0,
        citacoes=(_citacao(),), fonte_autorizada=True,
        fonte_vigente=True, fonte_confiavel=True,
    )


def _candidata():
    return CandidataRevisao(
        1, "a" * 64, "d" * 64, "conteudo", (_citacao(),),
        MotivoRevisao.VIGENCIA_INDETERMINADA,
    )


def _resultado(estado):
    if estado is EstadoRecuperacao.EVIDENCIA:
        evidencia = _evidencia()
        return ResultadoRecuperacao(estado, evidencias=(evidencia,), citacoes=evidencia.citacoes)
    if estado is EstadoRecuperacao.REVISAO_NECESSARIA:
        return ResultadoRecuperacao(
            estado, candidatas_revisao=(_candidata(),), revisao_necessaria=True, motivo="revisao"
        )
    return ResultadoRecuperacao(estado, revisao_necessaria=True, motivo=estado.value)


def _composicao(resultado):
    provedor = ProvedorTeste()
    executor = ExecutorTeste(resultado)
    ponte = PonteConsultaTextual(provedor, executor, modelo_codigo="m", dimensoes=2)
    return ComposicaoRecuperacaoTextual(ponte), provedor, executor


def test_consulta_textual_produz_resultado_ferramenta_e_chama_ponte_uma_vez():
    composicao, provedor, executor = _composicao(_resultado(EstadoRecuperacao.EVIDENCIA))
    resultado = composicao.executar("pergunta", limite=3)
    assert resultado.status is StatusFerramenta.SUCESSO
    assert resultado.evidencias
    assert provedor.chamadas == 1
    assert executor.chamadas == 1


@pytest.mark.parametrize(
    ("estado", "status"),
    [
        (EstadoRecuperacao.EVIDENCIA, StatusFerramenta.SUCESSO),
        (EstadoRecuperacao.REVISAO_NECESSARIA, StatusFerramenta.REVISAO_HUMANA),
        (EstadoRecuperacao.AUSENCIA, StatusFerramenta.SUCESSO),
        (EstadoRecuperacao.CONFLITO, StatusFerramenta.REVISAO_HUMANA),
        (EstadoRecuperacao.NAO_CONFIAVEL, StatusFerramenta.FALHA),
    ],
)
def test_preserva_mapeamento_dos_estados(estado, status):
    composicao, _, _ = _composicao(_resultado(estado))
    resultado = composicao.executar("pergunta")
    assert resultado.status is status
    assert resultado.metadados["estado_recuperacao"] == estado.value


def test_resultado_misto_preserva_evidencia_e_candidata_separadas():
    evidencia = _evidencia()
    candidata = _candidata()
    recuperacao = ResultadoRecuperacao(
        EstadoRecuperacao.REVISAO_NECESSARIA,
        evidencias=(evidencia,), citacoes=evidencia.citacoes,
        candidatas_revisao=(candidata,), revisao_necessaria=True, motivo="revisao",
    )
    composicao, _, _ = _composicao(recuperacao)
    resultado = composicao.executar("pergunta")
    assert resultado.evidencias == (evidencia,)
    assert resultado.candidatas_revisao == (candidata,)
    assert resultado.citacoes == evidencia.citacoes


def test_encaminha_o_resultado_original_para_a_conversao(monkeypatch):
    esperado = _resultado(EstadoRecuperacao.EVIDENCIA)
    composicao, _, _ = _composicao(esperado)
    recebidos = []

    def conversao(resultado):
        recebidos.append(resultado)
        return ResultadoFerramenta(status=StatusFerramenta.SUCESSO)

    import engenharia_dados.agentes.ferramenta_recuperacao_vetorial as modulo_ferramenta

    monkeypatch.setattr(modulo_ferramenta, "adaptar_resultado_recuperacao", conversao)
    composicao.executar("pergunta")
    assert recebidos == [esperado]


def test_excecao_da_ponte_e_propagada():
    class ProvedorFalho(ProvedorTeste):
        def gerar(self, solicitacao):
            raise RuntimeError("falha de provider")

    ponte = PonteConsultaTextual(
        ProvedorFalho(), ExecutorTeste(_resultado(EstadoRecuperacao.AUSENCIA)),
        modelo_codigo="m", dimensoes=2,
    )
    with pytest.raises(RuntimeError, match="provider"):
        ComposicaoRecuperacaoTextual(ponte).executar("pergunta")
