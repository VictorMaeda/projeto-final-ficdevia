from engenharia_dados.agentes import (
    EntradaFerramenta,
    FerramentaRecuperacaoVetorial,
    StatusFerramenta,
)
from engenharia_dados.recuperacao import SolicitacaoConsultaVetorial


def _entrada(**argumentos) -> EntradaFerramenta:
    return EntradaFerramenta("recuperacao_vetorial", "buscar_acervo_vetorial", argumentos, "corr-1")


def _args() -> dict:
    return {"modelo_codigo": "modelo", "dimensoes": 3, "vetor": [1.0, 2.0, 3.0], "limite": 2}


def test_ferramenta_executa_com_executor_injetado_e_preserva_ordem() -> None:
    recebido = []

    def executor(solicitacao: SolicitacaoConsultaVetorial):
        recebido.append(solicitacao)
        return [(2, "B", "b", None, None, 0.2), (1, "A", "a", "T", "u", 0.1)]

    resultado = FerramentaRecuperacaoVetorial(executor).executar(_entrada(**_args()))
    assert resultado.status is StatusFerramenta.SUCESSO
    assert [item["trecho_id"] for item in resultado.saida["trechos"]] == [2, 1]
    assert recebido[0].limite == 2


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
        raise RuntimeError("banco indisponível")

    resultado = FerramentaRecuperacaoVetorial(executor).executar(_entrada(**_args()))
    assert resultado.status is StatusFerramenta.FALHA
    assert resultado.erro.recuperavel is True
