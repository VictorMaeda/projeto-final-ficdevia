import json
from unittest.mock import Mock

import httpx
import pytest
from openai import APIStatusError, OpenAI

from backend.agente.contratos import ConsultaDocumental, Evidencia
from backend.esquemas.dicionario_resposta import DicionarioResposta
from backend.servicos import minuta_individual
from backend.servicos.minuta_individual import contexto_individual, redigir_minuta
from engenharia_dados.extracao.campos_solicitacao import extrair_campos


@pytest.mark.parametrize(
    ("status", "codigo", "retry_after", "falhas", "espera"),
    [
        (None, None, None, 1, 0.5),
        (503, None, "1.25", 1, 1.25),
        (503, None, None, 2, 0.5),
        (429, "insufficient_quota", None, 3, None),
        (429, None, "30", 3, None),
        (401, None, None, 3, None),
    ],
)
def test_provedor_repete_uma_vez_somente_falha_temporaria(
    monkeypatch, status, codigo, retry_after, falhas, espera,
):
    chamadas = []

    def responder(request):
        chamadas.append(request)
        if len(chamadas) <= falhas:
            if status is None:
                raise httpx.ReadTimeout("timeout simulado", request=request)
            headers = {"Retry-After": retry_after} if retry_after else {}
            return httpx.Response(status, headers=headers, json={"error": {"code": codigo}})
        return httpx.Response(200, json={"choices": [{"message": {"content": '{"resultado":"ok"}'}}]})

    def cliente(**kwargs):
        http_client = httpx.Client(transport=httpx.MockTransport(responder))
        return OpenAI(http_client=http_client, **kwargs)

    pausa = Mock()
    monkeypatch.setattr(minuta_individual, "OpenAI", cliente)
    monkeypatch.setattr(minuta_individual, "sleep", pausa)
    provedor = minuta_individual.ProvedorOpenAIRedacao(chave="teste-local", modelo="modelo", timeout=5)

    if falhas == 1:
        assert provedor.gerar({"categoria": "SED01"}) == {"resultado": "ok"}
    else:
        with pytest.raises(APIStatusError):
            provedor.gerar({"categoria": "SED01"})

    if espera is None:
        pausa.assert_not_called()
        assert len(chamadas) == 1
    else:
        pausa.assert_called_once_with(espera)
        assert len(chamadas) == 2
        assert chamadas[0].content == chamadas[1].content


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


def test_provedor_openai_corrige_citacao_ausente_automaticamente(monkeypatch):
    respostas = [
        {"resultado_proposto": "Orientar", "minuta_resposta": "Procure a escola.", "referencias": ["DOC-1"]},
        {"resultado_proposto": "Orientar", "minuta_resposta": "Procure a escola [DOC-1].", "referencias": ["DOC-1"]},
    ]
    chamadas = []

    def responder(request):
        chamadas.append(request)
        idx = min(len(chamadas) - 1, len(respostas) - 1)
        return httpx.Response(200, json={"choices": [{"message": {"content": json.dumps(respostas[idx])}}]})

    def cliente(**kwargs):
        return OpenAI(http_client=httpx.Client(transport=httpx.MockTransport(responder)), **kwargs)

    monkeypatch.setattr(minuta_individual, "OpenAI", cliente)
    provedor = minuta_individual.ProvedorOpenAIRedacao(chave="teste-local", modelo="gpt-4o-mini", timeout=10)
    _, texto, referencias = redigir_minuta(dicionario(), consulta(), provedor=provedor)
    assert len(chamadas) == 2
    assert texto == "Procure a escola [1]."
    assert referencias == ["DOC-1"]


def test_provedor_openai_usa_alias_curto_para_chunk_longo_e_fallback_limpa_html(monkeypatch):
    id_longo = "WEB_SED08_03:chunk:3be5bcd774c5ed5262bf51543172b45b80070d2fad28249f74f8d82c8e32e23b"
    consulta_html = ConsultaDocumental(
        estado="evidencia",
        evidencias=[
            Evidencia(
                id=id_longo,
                title="Portal MT — EJA",
                content=(
                    '-align-justify\\"><br></p><ul><li>Matrícula na EJA por área de conhecimento.</li></ul>", '
                    '"title": "Quem pode utilizar?", "updated_at": "2024-05-23T13:58:43.452Z"}'
                ),
                url="/api/acervo/WEB_SED08_03/documento",
            )
        ],
    )
    # 1. Fallback deterministico limpa HTML e metadados JSON
    _, texto_det, refs_det = redigir_minuta(dicionario(), consulta_html)
    assert "<ul>" not in texto_det and "updated_at" not in texto_det
    assert "Matrícula na EJA por área de conhecimento." in texto_det
    assert refs_det == [id_longo]

    # 2. Provedor OpenAI usa alias F1 no prompt e restaura ID longo na validacao
    def responder(request):
        corpo = json.loads(request.content.decode("utf-8"))
        assert "F1" in corpo["messages"][1]["content"]
        return httpx.Response(
            200,
            json={
                "choices": [
                    {
                        "message": {
                            "content": json.dumps(
                                {
                                    "resultado_proposto": "Orientar sobre matrícula EJA",
                                    "minuta_resposta": "A matrícula na EJA pode ser por área de conhecimento [F1].",
                                    "referencias": ["F1"],
                                }
                            )
                        }
                    }
                ]
            },
        )

    monkeypatch.setattr(
        minuta_individual,
        "OpenAI",
        lambda **kwargs: OpenAI(http_client=httpx.Client(transport=httpx.MockTransport(responder)), **kwargs),
    )
    provedor = minuta_individual.ProvedorOpenAIRedacao(chave="teste-local", modelo="gpt-4o-mini", timeout=10)
    _, texto_ia, refs_ia = redigir_minuta(dicionario(), consulta_html, provedor=provedor)
    assert texto_ia == "A matrícula na EJA pode ser por área de conhecimento [1]."
    assert refs_ia == [id_longo]
