import pytest

from engenharia_dados.recuperacao import (
    CandidataRevisao,
    EstadoRecuperacao,
    EvidenciaRecuperada,
    MotivoRevisao,
    PonteConsultaTextual,
    RespostaEmbeddings,
    ResultadoRecuperacao,
)
from engenharia_dados.recuperacao.contratos_recuperacao import CitacaoRecuperada


class ProvedorTeste:
    def __init__(self, vetor=(1.0, 2.0)):
        self.vetor = vetor
        self.solicitacao = None
        self.chamadas = 0

    def gerar(self, solicitacao):
        self.chamadas += 1
        self.solicitacao = solicitacao
        return RespostaEmbeddings(solicitacao.modelo_codigo, solicitacao.dimensoes, (self.vetor,))


class ExecutorTeste:
    def __init__(self, resultado):
        self.resultado = resultado
        self.solicitacao = None

    def executar(self, solicitacao):
        self.solicitacao = solicitacao
        return self.resultado


def _candidata():
    chunk_id = "a" * 64
    return CandidataRevisao(
        versao_documento_id=1,
        chunk_id=chunk_id,
        generation_id="b" * 64,
        conteudo="conteudo",
        citacoes=(
            CitacaoRecuperada(
                versao_documento_id=1,
                chunk_id=chunk_id,
                elemento_id=1,
                element_anchor="c" * 64,
                ordem_span=0,
            ),
        ),
        motivo=MotivoRevisao.VIGENCIA_INDETERMINADA,
    )


def _resultado(estado):
    if estado is EstadoRecuperacao.EVIDENCIA:
        return ResultadoRecuperacao(estado, evidencias=(_evidencia(),))
    if estado is EstadoRecuperacao.REVISAO_NECESSARIA:
        return ResultadoRecuperacao(
            estado,
            revisao_necessaria=True,
            motivo="revisao",
            candidatas_revisao=(_candidata(),),
        )
    return ResultadoRecuperacao(estado, revisao_necessaria=True, motivo=estado.value)


def _evidencia():
    chunk_id = "a" * 64
    return EvidenciaRecuperada(
        versao_documento_id=1,
        chunk_id=chunk_id,
        chunk_fingerprint="c" * 64,
        generation_id="b" * 64,
        conteudo="conteudo",
        ordem=0,
        citacoes=(),
        servicos_relacionados=(),
        fonte_autorizada=True,
        fonte_vigente=True,
        fonte_confiavel=True,
    )


def test_consulta_valida_gera_um_embedding_e_preserva_parametros():
    provedor = ProvedorTeste()
    executor = ExecutorTeste(_resultado(EstadoRecuperacao.AUSENCIA))
    resultado = PonteConsultaTextual(provedor, executor, modelo_codigo="modelo-v1", dimensoes=2).executar(
        "  pergunta  ", limite=7
    )
    assert resultado.estado is EstadoRecuperacao.AUSENCIA
    assert provedor.chamadas == 1
    assert provedor.solicitacao.textos == ("  pergunta  ",)
    assert provedor.solicitacao.modelo_codigo == "modelo-v1"
    assert executor.solicitacao.vetor == (1.0, 2.0)
    assert executor.solicitacao.modelo_codigo == "modelo-v1"
    assert executor.solicitacao.dimensoes == 2
    assert executor.solicitacao.limite == 7


@pytest.mark.parametrize("consulta", ["", " ", "\t\n"])
def test_rejeita_consulta_vazia(consulta):
    provedor = ProvedorTeste()
    ponte = PonteConsultaTextual(provedor, ExecutorTeste(_resultado(EstadoRecuperacao.AUSENCIA)), modelo_codigo="m", dimensoes=2)
    with pytest.raises(ValueError, match="consulta"):
        ponte.executar(consulta)
    assert provedor.chamadas == 0


def test_preserva_resultado_com_candidata_sem_reinterpretar():
    esperado = _resultado(EstadoRecuperacao.REVISAO_NECESSARIA)
    executor = ExecutorTeste(esperado)
    obtido = PonteConsultaTextual(ProvedorTeste(), executor, modelo_codigo="m", dimensoes=2).executar("pergunta")
    assert obtido is esperado
    assert obtido.candidatas_revisao == esperado.candidatas_revisao


def test_preserva_evidencia_aceita_sem_reinterpretar():
    esperado = ResultadoRecuperacao(
        EstadoRecuperacao.EVIDENCIA,
        evidencias=(_evidencia(),),
    )
    obtido = PonteConsultaTextual(
        ProvedorTeste(), ExecutorTeste(esperado), modelo_codigo="m", dimensoes=2
    ).executar("pergunta")
    assert obtido is esperado
    assert obtido.evidencias == esperado.evidencias


@pytest.mark.parametrize(
    "estado",
    [EstadoRecuperacao.EVIDENCIA, EstadoRecuperacao.AUSENCIA, EstadoRecuperacao.CONFLITO, EstadoRecuperacao.NAO_CONFIAVEL],
)
def test_preserva_todos_os_estados(estado):
    esperado = _resultado(estado)
    obtido = PonteConsultaTextual(ProvedorTeste(), ExecutorTeste(esperado), modelo_codigo="m", dimensoes=2).executar("pergunta")
    assert obtido is esperado
    assert obtido.estado is estado


def test_rejeita_resposta_do_provedor_com_modelo_invalido():
    class ProvedorInvalido(ProvedorTeste):
        def gerar(self, solicitacao):
            self.chamadas += 1
            return RespostaEmbeddings("outro-modelo", solicitacao.dimensoes, ((1.0, 2.0),))

    ponte = PonteConsultaTextual(ProvedorInvalido(), ExecutorTeste(_resultado(EstadoRecuperacao.AUSENCIA)), modelo_codigo="m", dimensoes=2)
    with pytest.raises(ValueError, match="modelo"):
        ponte.executar("pergunta")


def test_rejeita_quantidade_incorreta_de_vetores():
    class ProvedorInvalido(ProvedorTeste):
        def gerar(self, solicitacao):
            self.chamadas += 1
            return RespostaEmbeddings(solicitacao.modelo_codigo, solicitacao.dimensoes, ((1.0, 2.0), (3.0, 4.0)))

    ponte = PonteConsultaTextual(ProvedorInvalido(), ExecutorTeste(_resultado(EstadoRecuperacao.AUSENCIA)), modelo_codigo="m", dimensoes=2)
    with pytest.raises(ValueError, match="quantidade"):
        ponte.executar("pergunta")


def _resposta_invalida(vetores):
    resposta = object.__new__(RespostaEmbeddings)
    object.__setattr__(resposta, "modelo_codigo", "m")
    object.__setattr__(resposta, "dimensoes", 2)
    object.__setattr__(resposta, "vetores", vetores)
    return resposta


@pytest.mark.parametrize(
    ("vetores", "mensagem"),
    [
        (((1.0,),), "dimensão"),
        (((float("nan"), 2.0),), "finito"),
        (((float("inf"), 2.0),), "finito"),
        (((float("-inf"), 2.0),), "finito"),
    ],
)
def test_rejeita_vetores_com_dimensionalidade_ou_valores_invalidos(vetores, mensagem):
    class ProvedorInvalido(ProvedorTeste):
        def gerar(self, solicitacao):
            self.chamadas += 1
            return _resposta_invalida(vetores)

    ponte = PonteConsultaTextual(ProvedorInvalido(), ExecutorTeste(_resultado(EstadoRecuperacao.AUSENCIA)), modelo_codigo="m", dimensoes=2)
    with pytest.raises(ValueError, match=mensagem):
        ponte.executar("pergunta")


def test_propaga_falha_do_provedor_e_do_executor():
    class ProvedorFalho(ProvedorTeste):
        def gerar(self, solicitacao):
            raise RuntimeError("provider indisponivel")

    with pytest.raises(RuntimeError, match="provider"):
        PonteConsultaTextual(ProvedorFalho(), ExecutorTeste(_resultado(EstadoRecuperacao.AUSENCIA)), modelo_codigo="m", dimensoes=2).executar("pergunta")

    class ExecutorFalho:
        def executar(self, solicitacao):
            raise RuntimeError("executor indisponivel")

    with pytest.raises(RuntimeError, match="executor"):
        PonteConsultaTextual(ProvedorTeste(), ExecutorFalho(), modelo_codigo="m", dimensoes=2).executar("pergunta")
