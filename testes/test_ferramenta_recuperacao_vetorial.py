import pytest

from engenharia_dados.agentes import (
    EntradaFerramenta,
    FerramentaRecuperacaoVetorial,
    StatusFerramenta,
)
from engenharia_dados.recuperacao import (
    CandidataRevisao,
    CitacaoRecuperada,
    EstadoRecuperacao,
    EvidenciaRecuperada,
    MotivoRevisao,
    ResultadoRecuperacao,
    SolicitacaoConsultaVetorial,
)


def _entrada(**argumentos) -> EntradaFerramenta:
    return EntradaFerramenta("recuperacao_vetorial", "buscar_acervo_vetorial", argumentos, "corr-1")


def _args() -> dict:
    return {"modelo_codigo": "modelo", "dimensoes": 3, "vetor": [1.0, 2.0, 3.0], "limite": 2}


def _citacao() -> CitacaoRecuperada:
    return CitacaoRecuperada(1, "b" * 64, 2, "c" * 64, 0)


def _evidencia() -> EvidenciaRecuperada:
    return EvidenciaRecuperada(
        1,
        "b" * 64,
        "d" * 64,
        "e" * 64,
        "conteudo",
        0,
        citacoes=(_citacao(),),
        fonte_autorizada=True,
        fonte_vigente=True,
        fonte_confiavel=True,
    )


def _candidata() -> CandidataRevisao:
    return CandidataRevisao(
        1,
        "b" * 64,
        "e" * 64,
        "conteudo",
        (_citacao(),),
        MotivoRevisao.VIGENCIA_INDETERMINADA,
    )


def test_ferramenta_executa_com_executor_injetado_e_preserva_ordem() -> None:
    recebido = []

    def executor(solicitacao: SolicitacaoConsultaVetorial):
        recebido.append(solicitacao)
        return [(2, "B", "b", None, None, 0.2), (1, "A", "a", "T", "u", 0.1)]

    resultado = FerramentaRecuperacaoVetorial(executor).executar(_entrada(**_args()))
    assert resultado.status is StatusFerramenta.SUCESSO
    assert [item["trecho_id"] for item in resultado.saida["trechos"]] == [2, 1]
    assert recebido[0].limite == 2


def test_especificacao_descreve_operacao_somente_leitura_e_campos_reais() -> None:
    ferramenta = FerramentaRecuperacaoVetorial(lambda _: ())
    especificacao = ferramenta.especificacao()
    assert especificacao.nome == "recuperacao_vetorial"
    assert especificacao.operacoes == ("buscar_acervo_vetorial",)
    assert especificacao.somente_leitura is True
    assert set(especificacao.schema_entrada) == {"modelo_codigo", "dimensoes", "vetor", "limite"}
    assert set(especificacao.schema_saida) == {
        "estado", "motivo", "detalhes", "evidencias", "citacoes", "candidatas_revisao", "trechos"
    }
    assert set(especificacao.schema_saida["trechos"]["itens"]) == {
        "trecho_id", "conteudo", "identificador", "titulo", "url_origem", "distancia"
    }


def test_especificacao_e_imutavel() -> None:
    especificacao = FerramentaRecuperacaoVetorial(lambda _: ()).especificacao()
    try:
        especificacao.operacoes += ("outra",)
    except AttributeError:
        pass
    else:
        raise AssertionError("especificacao deve ser imutável")


def test_ferramenta_aceita_retorno_vazio() -> None:
    resultado = FerramentaRecuperacaoVetorial(lambda solicitacao: ()).executar(_entrada(**_args()))
    assert resultado.status is StatusFerramenta.SUCESSO
    assert resultado.saida == {"trechos": []}


def test_ferramenta_rejeita_operacao_desconhecida() -> None:
    entrada = EntradaFerramenta("recuperacao_vetorial", "outra", {}, "corr-1")
    resultado = FerramentaRecuperacaoVetorial(lambda _: ()).executar(entrada)
    assert resultado.status is StatusFerramenta.FALHA
    assert resultado.erro.codigo == "operacao_nao_autorizada"


def test_ferramenta_rejeita_argumentos_invalidos() -> None:
    resultado = FerramentaRecuperacaoVetorial(lambda _: ()).executar(_entrada(modelo_codigo="m"))
    assert resultado.status is StatusFerramenta.FALHA
    assert resultado.erro.codigo == "argumentos_invalidos"


def test_ferramenta_classifica_falha_do_executor_como_recuperavel() -> None:
    def executor(_):
        raise RuntimeError("postgresql://usuario:senha@host/interno")

    resultado = FerramentaRecuperacaoVetorial(executor).executar(_entrada(**_args()))
    assert resultado.status is StatusFerramenta.FALHA
    assert resultado.erro.recuperavel is True
    assert resultado.erro.mensagem == "serviço de recuperação indisponível"
    assert "senha" not in resultado.erro.mensagem


def test_ferramenta_preserva_evidencias_citacoes_e_metadados_com_resultado_completo() -> None:
    evidencia = _evidencia()
    recuperacao = ResultadoRecuperacao(
        EstadoRecuperacao.EVIDENCIA,
        evidencias=(evidencia,),
        citacoes=evidencia.citacoes,
        detalhes={"origem": "postgres"},
    )
    resultado = FerramentaRecuperacaoVetorial(lambda _: recuperacao).executar(_entrada(**_args()))
    assert resultado.status is StatusFerramenta.SUCESSO
    assert resultado.evidencias == (evidencia,)
    assert resultado.citacoes == evidencia.citacoes
    assert resultado.metadados["estado_recuperacao"] == "evidencia"
    assert resultado.metadados["detalhes"] == {"origem": "postgres"}


def test_ferramenta_preserva_candidatas_separadas_em_revisao() -> None:
    candidata = _candidata()
    recuperacao = ResultadoRecuperacao(
        EstadoRecuperacao.REVISAO_NECESSARIA,
        candidatas_revisao=(candidata,),
        revisao_necessaria=True,
        motivo="vigencia indeterminada",
        detalhes={"fonte": "catalogo"},
    )
    resultado = FerramentaRecuperacaoVetorial(lambda _: recuperacao).executar(_entrada(**_args()))
    assert resultado.status is StatusFerramenta.REVISAO_HUMANA
    assert not resultado.evidencias
    assert resultado.candidatas_revisao == (candidata,)
    assert resultado.erro.mensagem == "vigencia indeterminada"
    assert resultado.metadados["detalhes"] == {"fonte": "catalogo"}


def test_ferramenta_preserva_resultado_misto() -> None:
    evidencia = _evidencia()
    candidata = _candidata()
    recuperacao = ResultadoRecuperacao(
        EstadoRecuperacao.REVISAO_NECESSARIA,
        evidencias=(evidencia,),
        citacoes=evidencia.citacoes,
        candidatas_revisao=(candidata,),
        revisao_necessaria=True,
        motivo="revisao",
    )
    resultado = FerramentaRecuperacaoVetorial(lambda _: recuperacao).executar(_entrada(**_args()))
    assert resultado.evidencias == (evidencia,)
    assert resultado.candidatas_revisao == (candidata,)
    assert resultado.citacoes == evidencia.citacoes


@pytest.mark.parametrize(
    ("estado", "status", "erro_codigo"),
    [
        (EstadoRecuperacao.AUSENCIA, StatusFerramenta.SUCESSO, None),
        (EstadoRecuperacao.CONFLITO, StatusFerramenta.REVISAO_HUMANA, "conflito_proveniencia"),
        (EstadoRecuperacao.NAO_CONFIAVEL, StatusFerramenta.FALHA, "recuperacao_nao_confiavel"),
    ],
)
def test_ferramenta_preserva_estados_sem_promover_evidencias(estado, status, erro_codigo) -> None:
    recuperacao = ResultadoRecuperacao(
        estado,
        revisao_necessaria=True,
        motivo=f"motivo-{estado.value}",
    )
    resultado = FerramentaRecuperacaoVetorial(lambda _: recuperacao).executar(_entrada(**_args()))
    assert resultado.status is status
    assert not resultado.evidencias
    assert not resultado.candidatas_revisao
    if erro_codigo is not None:
        assert resultado.erro.codigo == erro_codigo
    assert resultado.metadados["estado_recuperacao"] == estado.value
