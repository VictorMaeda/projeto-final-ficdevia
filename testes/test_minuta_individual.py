import json
from unittest.mock import Mock

import pytest

from backend.agente.contratos import ConsultaDocumental, Evidencia
from backend.esquemas.dicionario_resposta import DicionarioResposta
from backend.servicos.minuta_individual import contexto_individual, redigir_minuta
from engenharia_dados.extracao.campos_solicitacao import extrair_campos


def dicionario():
    return DicionarioResposta(
        protocolo="SEDUC-2026-TESTE",
        categoria="SED01",
        situacao="aguardando_revisao",
        versao=1,
        dados_extraidos={
            "texto_mascarado": "Meu telefone é 65999990000 e CPF 123.456.789-01.",
            "campos_formulario": {
                "nome": "Pessoa de Teste",
                "municipio": "Cuiabá",
                "email": "pessoa@teste.local",
            },
            "anexos": [
                {
                    "arquivo": "pessoa@teste.local.json",
                    "formato": "json",
                    "trechos_origem": [{"pagina": 2, "trecho": "Município: Cuiabá"}],
                    "tabelas": [{"registros": [{"telefone": "65999990000", "etapa": "EJA"}]}],
                }
            ],
        },
    )


def consulta():
    return ConsultaDocumental(
        estado="evidencia",
        evidencias=[
            Evidencia(
                id="DOC-1", title="Manual", content="Procure a unidade escolar.", url="/manual"
            ),
        ],
    )


def test_contexto_utiliza_trechos_reais_e_remove_campos_pessoais():
    contexto = contexto_individual(dicionario(), consulta())
    serializado = json.dumps(contexto, ensure_ascii=False)
    assert contexto["anexos"][0]["trechos"][0]["pagina"] == 2
    assert "Município: Cuiabá" in serializado
    for pessoal in ["123.456.789-01", "65999990000", "pessoa@teste.local", "Pessoa de Teste"]:
        assert pessoal not in serializado


@pytest.mark.parametrize("estado", ["ausente", "indisponivel", "revisao_necessaria"])
def test_sem_evidencia_nao_chama_modelo_nem_expoe_candidatas(estado):
    provedor = Mock()
    candidatas = consulta().model_copy(update={"estado": estado})
    _, minuta, referencias = redigir_minuta(dicionario(), candidatas, provedor=provedor)
    assert "evidências institucionais suficientes" in minuta
    assert referencias == [] and "Procure a unidade escolar" not in minuta
    provedor.gerar.assert_not_called()


@pytest.mark.parametrize(
    "referencias,texto",
    [
        (["INVENTADA"], "Siga o procedimento [INVENTADA]."),
        (["DOC-1"], "Siga o procedimento sem citar a fonte."),
    ],
)
def test_redacao_invalida_nao_e_aceita(referencias, texto):
    provedor = Mock()
    provedor.gerar.return_value = {
        "resultado_proposto": "Conferir",
        "minuta_resposta": texto,
        "referencias": referencias,
    }
    with pytest.raises(ValueError):
        redigir_minuta(dicionario(), consulta(), provedor=provedor)


def test_sem_ia_a_minuta_tem_trechos_e_citacoes_verificadas():
    _, texto, referencias = redigir_minuta(dicionario(), consulta())
    assert "Procure a unidade escolar." in texto and "[1]" in texto
    assert "[DOC-1]" not in texto
    assert referencias == ["DOC-1"]


def test_redacao_ia_converte_ids_de_chunk_em_numeros_e_deduplica_documento():
    consulta_multi = ConsultaDocumental(
        estado="evidencia",
        evidencias=[
            Evidencia(id="WEB_SED01_03:chunk:aaa", title="Manual Matrícula 2027", content="Passo 1.", url="/doc1"),
            Evidencia(id="WEB_SED01_03:chunk:bbb", title="Manual Matrícula 2027", content="Passo 2.", url="/doc1"),
            Evidencia(id="WEB_SED02_01:chunk:ccc", title="Portaria Transferência", content="Regra.", url="/doc2"),
        ],
    )
    provedor = Mock()
    provedor.gerar.return_value = {
        "resultado_proposto": "Orientar o cidadão",
        "minuta_resposta": (
            "Acesse o portal [WEB_SED01_03:chunk:aaa] e confirme os documentos "
            "[WEB_SED01_03:chunk:bbb]. Veja também a norma [WEB_SED02_01:chunk:ccc]."
        ),
        "referencias": [
            "WEB_SED01_03:chunk:aaa",
            "WEB_SED01_03:chunk:bbb",
            "WEB_SED02_01:chunk:ccc",
        ],
    }
    _, texto, referencias = redigir_minuta(dicionario(), consulta_multi, provedor=provedor)
    assert ":chunk:" not in texto
    assert "Acesse o portal [1] e confirme os documentos [1]. Veja também a norma [2]." == texto
    assert referencias == ["WEB_SED01_03:chunk:aaa", "WEB_SED02_01:chunk:ccc"]


def test_campos_extraidos_exigem_evidencia_e_detectam_conflitos():
    fontes = [
        {
            "arquivo": "pedido.json",
            "pagina": 1,
            "texto": '{"municipio":"Cuiabá","documentos":["RG"]}',
        }
    ]
    campos, verificacoes, conflitos = extrair_campos(
        fontes, {"municipio": "Várzea Grande", "escola_citada": "Escola Inventada"}
    )
    assert campos["municipio"] == "Cuiabá"
    assert "escola_citada" not in campos
    assert campos["documentos_mencionados"] == ["RG"] and not conflitos
    assert verificacoes[0]["origem"] == {"arquivo": "pedido.json", "pagina": 1}
    fontes.append({"arquivo": "outro.txt", "texto": "Município: Sinop"})
    campos, _, conflitos = extrair_campos(fontes)
    assert "municipio" not in campos and conflitos
