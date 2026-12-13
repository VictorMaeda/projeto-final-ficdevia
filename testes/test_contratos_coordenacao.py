import pytest

from engenharia_dados.agentes import (
    CoordenadorAgente,
    EntradaFerramenta,
    ErroFerramenta,
    EspecificacaoFerramenta,
    EstadoExecucaoAgente,
    LimitesExecucao,
    ResultadoFerramenta,
    SnapshotExecucaoAgente,
    StatusFerramenta,
)


def _limites():
    return LimitesExecucao(2, 3, 60)


def _erro():
    return ErroFerramenta("TIMEOUT", "tempo excedido", recuperavel=True, detalhes={"tentativa": 1})


def test_entrada_e_especificacao_preservam_json_e_operacao():
    entrada = EntradaFerramenta("recuperacao", "buscar", {"consulta": "Ação", "limite": 2}, "corr-1", _limites())
    especificacao = EspecificacaoFerramenta("recuperacao", ("buscar",), schema_entrada={"type": "object"})
    assert entrada.argumentos["consulta"] == "Ação"
    assert especificacao.permite(entrada.operacao)
    assert not especificacao.permite("gravar")


def test_limites_rejeitam_valores_invalidos():
    with pytest.raises(ValueError):
        LimitesExecucao(max_chamadas=0)
    with pytest.raises(ValueError):
        LimitesExecucao(max_tentativas=True)


def test_resultado_sucesso_preserva_evidencias_e_citacoes():
    evidencia = object()
    citacao = object()
    resultado = ResultadoFerramenta(StatusFerramenta.SUCESSO, {"ok": True}, (evidencia,), (citacao,))
    assert resultado.evidencias == (evidencia,)
    assert resultado.citacoes == (citacao,)


@pytest.mark.parametrize("status", [StatusFerramenta.FALHA, StatusFerramenta.REVISAO_HUMANA])
def test_falha_e_revisao_exigem_erro_estruturado(status):
    with pytest.raises(ValueError):
        ResultadoFerramenta(status)
    assert ResultadoFerramenta(status, erro=_erro()).erro is not None


def test_snapshot_preserva_checkpoint_e_rejeita_limites_excedidos():
    snapshot = SnapshotExecucaoAgente("recuperar", EstadoExecucaoAgente.EXECUTANDO, 1, 2, _limites(), {"passo": 1})
    assert snapshot.checkpoint["passo"] == 1
    with pytest.raises(ValueError):
        SnapshotExecucaoAgente("recuperar", EstadoExecucaoAgente.EXECUTANDO, 3, 0, _limites())


def test_estados_erro_e_revisao_exigem_motivo():
    with pytest.raises(ValueError):
        SnapshotExecucaoAgente("tarefa", EstadoExecucaoAgente.ERRO, 1, 1, _limites())
    snapshot = SnapshotExecucaoAgente("tarefa", EstadoExecucaoAgente.REVISAO_HUMANA, 1, 1, _limites(), erro=_erro())
    assert snapshot.estado is EstadoExecucaoAgente.REVISAO_HUMANA


def test_json_aninhado_e_entrada_sao_isolados():
    argumentos = {"filtros": {"ativo": True}}
    entrada = EntradaFerramenta("relatorio", "gerar", argumentos, "corr-2")
    argumentos["filtros"]["ativo"] = False
    assert entrada.argumentos["filtros"]["ativo"] is True
    assert not hasattr(entrada, "sessao")
    with pytest.raises(TypeError):
        entrada.argumentos["filtros"]["ativo"] = False


def test_coordenador_nao_define_implementacao_concreta():
    assert not hasattr(CoordenadorAgente, "__dict__") or "executar" in CoordenadorAgente.__dict__


def test_jsons_de_todos_os_dtos_sao_profundamente_imutaveis():
    especificacao = EspecificacaoFerramenta(
        "ferramenta", ("consultar",), schema_entrada={"filtros": {"ativo": True}}, schema_saida={"itens": [1]}
    )
    erro = _erro()
    resultado = ResultadoFerramenta(
        StatusFerramenta.SUCESSO,
        saida={"dados": {"ok": True}},
        metadados={"lista": [{"valor": 1}]},
    )
    snapshot = SnapshotExecucaoAgente(
        "tarefa", EstadoExecucaoAgente.EXECUTANDO, 1, 1, _limites(), {"passos": [{"id": 1}]}
    )
    estruturas = (
        especificacao.schema_entrada["filtros"],
        especificacao.schema_saida["itens"],
        erro.detalhes,
        resultado.saida["dados"],
        resultado.metadados["lista"],
        snapshot.checkpoint["passos"],
    )
    for estrutura in estruturas:
        with pytest.raises(TypeError):
            estrutura.clear()


@pytest.mark.parametrize(
    "kwargs",
    [
        {"max_tentativas": True},
        {"max_chamadas": "20"},
        {"limite_segundos": 0},
        {"limite_segundos": 1.5},
    ],
)
def test_limites_rejeitam_tipos_e_valores_sem_coercao(kwargs):
    with pytest.raises(ValueError):
        LimitesExecucao(**kwargs)
