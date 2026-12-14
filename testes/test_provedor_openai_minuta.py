from types import SimpleNamespace

import pytest

from engenharia_dados.relatorios import ProvedorOpenAIMinuta, RespostaMinutaEstruturada


def _cliente(conteudo: str):
    return SimpleNamespace(
        chat=SimpleNamespace(
            completions=SimpleNamespace(
                create=lambda **kwargs: SimpleNamespace(
                    choices=[SimpleNamespace(message=SimpleNamespace(content=conteudo))]
                )
            )
        )
    )


def test_provedor_converte_json_estruturado_e_preserva_instrucao() -> None:
    chamada = {}
    cliente = _cliente('{"texto":"Resumo", "indicadores_referenciados":{"total": 3}}')
    original = cliente.chat.completions.create
    cliente.chat.completions.create = lambda **kwargs: (chamada.update(kwargs) or original(**kwargs))
    resposta = ProvedorOpenAIMinuta("modelo-teste", cliente=cliente).gerar_minuta("snapshot")
    assert resposta == RespostaMinutaEstruturada("Resumo", {"total": 3})
    assert chamada["model"] == "modelo-teste"
    assert chamada["response_format"] == {"type": "json_object"}
    assert chamada["messages"][1]["content"] == "snapshot"


@pytest.mark.parametrize("conteudo", ["não-json", "", '{"texto":"x"}', '{"texto":"x","indicadores_referenciados":{},"extra":1}'])
def test_provedor_rejeita_resposta_incompatível(conteudo: str) -> None:
    with pytest.raises((ValueError, TypeError)):
        ProvedorOpenAIMinuta("modelo", cliente=_cliente(conteudo)).gerar_minuta("snapshot")


def test_provedor_propagada_falha_do_cliente() -> None:
    erro = RuntimeError("falha externa")
    cliente = SimpleNamespace(
        chat=SimpleNamespace(completions=SimpleNamespace(create=lambda **kwargs: (_ for _ in ()).throw(erro)))
    )
    with pytest.raises(RuntimeError, match="falha externa"):
        ProvedorOpenAIMinuta("modelo", cliente=cliente).gerar_minuta("snapshot")


def test_provedor_rejeita_instrucao_vazia_sem_chamar_cliente() -> None:
    chamado = False

    def create(**kwargs):
        nonlocal chamado
        chamado = True

    cliente = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create)))
    with pytest.raises(ValueError):
        ProvedorOpenAIMinuta("modelo", cliente=cliente).gerar_minuta(" ")
    assert not chamado
