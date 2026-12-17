"""Testes de integração dos adaptadores RF05 (recuperação) e RF08 (minuta) no portal."""

from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.agente.adaptador_rf05 import AdaptadorRecuperacaoRF05, adaptar_resultado_rf05
from backend.agente.coordenador import CoordenadorAgno
from backend.banco.modelos import EventoAuditoria, RelatorioGerencial
from backend.servicos.relatorios_rf08 import (
    VERSAO_PROMPT_RF08,
    construir_snapshot_rf08,
    gerar_minuta_portal_rf08,
)
from engenharia_dados.recuperacao.contratos_recuperacao import (
    CandidataRevisao,
    CitacaoRecuperada,
    EstadoRecuperacao,
    EvidenciaRecuperada,
    MotivoRevisao,
    ResultadoRecuperacao,
)
from engenharia_dados.relatorios.contratos_indicadores import (
    EstadoIndicadores,
    RespostaMinutaEstruturada,
)
from testes.test_agente_agno import modelo_simulado
from testes.test_integracao_web_dados import _criar_cliente


def _sha(semente: str) -> str:
    return hashlib.sha256(semente.encode("utf-8")).hexdigest()


def _citacao_exemplo(chunk_id: str) -> CitacaoRecuperada:
    return CitacaoRecuperada(
        versao_documento_id=10,
        chunk_id=chunk_id,
        elemento_id=1,
        element_anchor=_sha(f"anchor-{chunk_id}"),
        ordem_span=1,
        localizacao={"pagina": 1},
        offset_original_inicio=0,
        offset_original_fim=40,
        offset_normalizado_inicio=0,
        offset_normalizado_fim=40,
    )


def _evidencia_rf05(
    semente: str = "chk-1",
    *,
    codigo: str = "DOC-MAT-01",
    servicos: tuple[str, ...] | None = ("SED01",),
    secao: str | None = "Requisitos",
    conteudo: str = "A matrícula exige documento de identificação e comprovante de residência.",
) -> EvidenciaRecuperada:
    chunk_id = _sha(semente)
    return EvidenciaRecuperada(
        versao_documento_id=10,
        chunk_id=chunk_id,
        chunk_fingerprint=_sha(f"fp-{semente}"),
        generation_id=_sha("gen-1"),
        conteudo=conteudo,
        ordem=1,
        citacoes=(_citacao_exemplo(chunk_id),),
        codigo_documento=codigo,
        titulo_fonte="Portaria de Matrícula SEDUC",
        sha256_documento="a" * 64,
        secao=secao,
        servicos_relacionados=servicos,
        fonte_autorizada=True,
        fonte_vigente=True,
        fonte_confiavel=True,
    )


def test_adaptar_resultado_rf05_mapeia_evidencia_filtro_servico_e_limite():
    evidencias = tuple(
        _evidencia_rf05(f"chk-{i}", servicos=("SED01",) if i < 10 else ("SED02",))
        for i in range(12)
    )
    citacoes = tuple(c for ev in evidencias for c in ev.citacoes)
    resultado = ResultadoRecuperacao(
        estado=EstadoRecuperacao.EVIDENCIA,
        evidencias=evidencias,
        citacoes=citacoes,
    )

    filtrado_sed01 = adaptar_resultado_rf05(resultado, servico="SED01")
    assert filtrado_sed01.estado == "evidencia"
    assert len(filtrado_sed01.evidencias) == 8
    assert filtrado_sed01.evidencias[0].id == f"DOC-MAT-01:chunk:{_sha('chk-0')}"
    assert filtrado_sed01.evidencias[0].title == "Portaria de Matrícula SEDUC — Requisitos"
    assert filtrado_sed01.evidencias[0].url == "/api/acervo/DOC-MAT-01/documento"

    filtrado_sed02 = adaptar_resultado_rf05(resultado, servico="SED02")
    assert filtrado_sed02.estado == "evidencia"
    assert len(filtrado_sed02.evidencias) == 2

    filtrado_ausente = adaptar_resultado_rf05(resultado, servico="SED09")
    assert filtrado_ausente.estado == "ausente"
    assert filtrado_ausente.evidencias == []


@pytest.mark.parametrize(
    "resultado,estado_esperado",
    [
        (
            ResultadoRecuperacao(
                estado=EstadoRecuperacao.AUSENCIA,
                revisao_necessaria=True,
                motivo="sem match",
            ),
            "ausente",
        ),
        (
            ResultadoRecuperacao(
                estado=EstadoRecuperacao.REVISAO_NECESSARIA,
                evidencias=(_evidencia_rf05("chk-ok"),),
                citacoes=(_citacao_exemplo(_sha("chk-ok")),),
                revisao_necessaria=True,
                motivo="vigência indeterminada",
                candidatas_revisao=(
                    CandidataRevisao(
                        versao_documento_id=10,
                        chunk_id=_sha("chk-pendente"),
                        generation_id=_sha("gen-1"),
                        conteudo="Trecho pendente que não pode vazar.",
                        citacoes=(_citacao_exemplo(_sha("chk-pendente")),),
                        motivo=MotivoRevisao.VIGENCIA_INDETERMINADA,
                    ),
                ),
            ),
            "revisao_necessaria",
        ),
        (
            ResultadoRecuperacao(
                estado=EstadoRecuperacao.CONFLITO,
                revisao_necessaria=True,
                motivo="conflito de proveniência",
            ),
            "revisao_necessaria",
        ),
        (
            ResultadoRecuperacao(
                estado=EstadoRecuperacao.NAO_CONFIAVEL,
                revisao_necessaria=True,
                motivo="fonte não confiável",
            ),
            "revisao_necessaria",
        ),
    ],
)
def test_adaptar_resultado_rf05_nao_expoe_candidatas_nem_conflitos(resultado, estado_esperado):
    consulta = adaptar_resultado_rf05(resultado)
    assert consulta.estado == estado_esperado
    assert consulta.evidencias == []


def test_adaptador_rf05_executa_ponte_vetorial_em_sessao_propria_postgres(monkeypatch):
    engine = MagicMock()
    engine.dialect.name = "postgresql"

    sessao_mock = MagicMock(spec=Session)
    sessao_cm = MagicMock()
    sessao_cm.__enter__.return_value = sessao_mock
    sessao_cm.__exit__.return_value = False
    monkeypatch.setattr("backend.agente.adaptador_rf05.Session", lambda eng: sessao_cm)
    monkeypatch.setattr(
        "backend.agente.adaptador_rf05.inspect",
        lambda conn: SimpleNamespace(has_table=lambda *a, **kw: True),
    )

    evidencia = _evidencia_rf05("chk-vetorial", codigo="PORTARIA-2026", servicos=("SED01",))
    ponte_mock = MagicMock()
    ponte_mock.executar.return_value = ResultadoRecuperacao(
        estado=EstadoRecuperacao.EVIDENCIA,
        evidencias=(evidencia,),
        citacoes=evidencia.citacoes,
    )
    monkeypatch.setattr(
        "backend.agente.adaptador_rf05.PonteConsultaTextual",
        lambda **kwargs: ponte_mock,
    )

    provedor_fake = MagicMock()
    adaptador = AdaptadorRecuperacaoRF05(
        engine,
        modelo_codigo="text-embedding-3-small",
        dimensoes=1536,
        provedor_embeddings=provedor_fake,
    )
    consulta = adaptador.buscar("Quais documentos para matrícula?", "SED01")

    assert consulta.estado == "evidencia"
    assert len(consulta.evidencias) == 1
    assert consulta.evidencias[0].id == f"PORTARIA-2026:chunk:{_sha('chk-vetorial')}"
    assert consulta.evidencias[0].url == "/api/acervo/PORTARIA-2026/documento"
    ponte_mock.executar.assert_called_once_with("Quais documentos para matrícula?", limite=8)
    assert sessao_mock.execute.call_count == 2  # SET TRANSACTION READ ONLY + statement_timeout


def test_adaptador_rf05_delega_textual_quando_tabela_rf05_ausente_no_postgres(monkeypatch):
    engine = MagicMock()
    engine.dialect.name = "postgresql"

    sessao_cm = MagicMock()
    sessao_cm.__enter__.return_value = MagicMock()
    sessao_cm.__exit__.return_value = False
    monkeypatch.setattr("backend.agente.adaptador_rf05.Session", lambda eng: sessao_cm)
    monkeypatch.setattr(
        "backend.agente.adaptador_rf05.inspect",
        lambda conn: SimpleNamespace(has_table=lambda *a, **kw: False),
    )

    fallback = MagicMock()
    fallback.buscar.return_value = adaptar_resultado_rf05(
        ResultadoRecuperacao(
            estado=EstadoRecuperacao.AUSENCIA,
            revisao_necessaria=True,
            motivo="sem resultados",
        )
    )

    adaptador = AdaptadorRecuperacaoRF05(
        engine,
        modelo_codigo="text-embedding-3-small",
        dimensoes=1536,
        provedor_embeddings=MagicMock(),
        fallback_textual=fallback,
    )
    consulta = adaptador.buscar("matrícula", "SED01")
    assert consulta.estado == "ausente"
    fallback.buscar.assert_called_once_with("matrícula", "SED01")


def test_adaptador_rf05_retorna_indisponivel_quando_ponte_falha(monkeypatch):
    engine = MagicMock()
    engine.dialect.name = "postgresql"

    sessao_cm = MagicMock()
    sessao_cm.__enter__.return_value = MagicMock(spec=Session)
    sessao_cm.__exit__.return_value = False
    monkeypatch.setattr("backend.agente.adaptador_rf05.Session", lambda eng: sessao_cm)
    monkeypatch.setattr(
        "backend.agente.adaptador_rf05.inspect",
        lambda conn: SimpleNamespace(has_table=lambda *a, **kw: True),
    )
    ponte_mock = MagicMock()
    ponte_mock.executar.side_effect = RuntimeError("erro de rede openai")
    monkeypatch.setattr(
        "backend.agente.adaptador_rf05.PonteConsultaTextual",
        lambda **kwargs: ponte_mock,
    )

    adaptador = AdaptadorRecuperacaoRF05(
        engine,
        modelo_codigo="text-embedding-3-small",
        dimensoes=1536,
        provedor_embeddings=MagicMock(),
    )
    assert adaptador.buscar("matrícula").estado == "indisponivel"
    ponte_mock.executar.assert_called_once()


def test_chat_usa_adaptador_rf05_e_retorna_fonte_verificada(tmp_path):
    client, _ = _criar_cliente(tmp_path)
    ev = _evidencia_rf05("chk-portal-1", codigo="NORMA-SED01", servicos=("SED01",))

    class RecuperadorRF05Teste:
        def buscar(self, pergunta, servico=None):
            return adaptar_resultado_rf05(
                ResultadoRecuperacao(
                    estado=EstadoRecuperacao.EVIDENCIA,
                    evidencias=(ev,),
                    citacoes=ev.citacoes,
                ),
                servico=servico,
            )

    client.app.state.recuperador_documental = RecuperadorRF05Teste()
    ref_esperada = f"NORMA-SED01:chunk:{_sha('chk-portal-1')}"
    model, _, openai_client = modelo_simulado(
        referencias=[ref_esperada],
        ferramenta="recuperar_documentos",
        argumentos={"pergunta": "documentos para matrícula", "servico": "SED01"},
    )
    client.app.state.agente_factory = lambda tools: CoordenadorAgno(
        tools, modelo="gpt-4o-mini", chave="", model=model
    )
    try:
        with client:
            assert (
                client.post(
                    "/api/auth/login",
                    json={"email": "cidadao@demo.local", "password": "demo1234"},
                ).status_code
                == 200
            )
            resp = client.post(
                "/api/chat/mensagens",
                json={"message": "Quais documentos preciso para matrícula?"},
            )
            assert resp.status_code == 200
            body = resp.json()
            assert body["mode"] == "agno"
            assert body["escalated"] is False
            assert body["sources"] == [
                {
                    "id": ref_esperada,
                    "title": "Portaria de Matrícula SEDUC — Requisitos",
                    "url": "/api/acervo/NORMA-SED01/documento",
                }
            ]
    finally:
        openai_client.close()


def _snapshot_portal_exemplo(*, total: int = 4) -> dict:
    if total == 0:
        return {
            "total": 0,
            "completed": 0,
            "pending": 0,
            "review": 0,
            "rejected": 0,
            "approved": 0,
            "completion_rate": None,
            "average_hours": None,
            "average_hours_count": 0,
            "satisfaction": None,
            "rating_count": 0,
            "data_version": 5,
        }
    return {
        "total": total,
        "completed": 2,
        "pending": 1,
        "review": 1,
        "rejected": 0,
        "approved": 2,
        "completion_rate": 50.0,
        "average_hours": 12.5,
        "average_hours_count": 2,
        "satisfaction": 4.5,
        "rating_count": 2,
        "data_version": 18,
    }


def test_rf08_construcao_snapshot_e_minuta_estruturada_com_provedor():
    p_ini = datetime(2026, 12, 1, tzinfo=UTC)
    p_fim = datetime(2026, 12, 14, tzinfo=UTC)
    snap, limitacoes = construir_snapshot_rf08(
        _snapshot_portal_exemplo(total=4),
        periodo_inicio=p_ini,
        periodo_fim=p_fim,
        filtros={"categoria": "SED01"},
    )
    assert snap.estado is EstadoIndicadores.COMPLETO
    assert snap.filtros.categorias == ("SED01",)
    assert limitacoes == ()

    class ProvedorValido:
        def gerar_minuta(self, instrucao: str) -> RespostaMinutaEstruturada:
            dados = json.loads(instrucao.split("Snapshot: ", 1)[1])
            return RespostaMinutaEstruturada(
                texto="Foram registradas 4 solicitações, com 2 respondidas (50.0%) e média de 12.5 horas.",
                indicadores_referenciados=dados["indicadores"],
            )

    res = gerar_minuta_portal_rf08(
        _snapshot_portal_exemplo(total=4),
        periodo_inicio=p_ini,
        periodo_fim=p_fim,
        filtros={"categoria": "SED01"},
        modelo="gpt-4o-mini",
        provedor_minuta=ProvedorValido(),
    )
    assert res.origem == "openai"
    assert res.modelo == "gpt-4o-mini"
    assert res.versao_prompt == VERSAO_PROMPT_RF08
    assert res.minuta.revisao_necessaria is False
    assert "4 solicitações" in res.minuta.texto


def test_rf08_rejeita_indicador_divergente_e_aciona_fallback_com_revisao():
    p_ini = datetime(2026, 12, 1, tzinfo=UTC)
    p_fim = datetime(2026, 12, 14, tzinfo=UTC)

    class ProvedorAlucinado:
        def gerar_minuta(self, instrucao: str) -> RespostaMinutaEstruturada:
            dados = json.loads(instrucao.split("Snapshot: ", 1)[1])
            adulterado = dict(dados["indicadores"])
            adulterado["total_solicitacoes"] = 999
            return RespostaMinutaEstruturada(
                texto="Foram registradas 999 solicitações.",
                indicadores_referenciados=adulterado,
            )

    res = gerar_minuta_portal_rf08(
        _snapshot_portal_exemplo(total=4),
        periodo_inicio=p_ini,
        periodo_fim=p_fim,
        filtros={},
        modelo="gpt-4o-mini",
        provedor_minuta=ProvedorAlucinado(),
    )
    assert res.origem == "deterministico"
    assert res.modelo is None
    assert res.minuta.revisao_necessaria is True
    assert "indicador divergente" in (res.fallback_motivo or "")
    assert "999" not in res.minuta.texto
    assert "4 solicitações" in res.minuta.texto


def test_rf08_snapshot_ausente_marca_revisao_necessaria_e_persiste_em_relatorios(tmp_path):
    client, _ = _criar_cliente(tmp_path)
    with client:
        assert (
            client.post(
                "/api/auth/login",
                json={"email": "servidor@demo.local", "password": "demo1234"},
            ).status_code
            == 200
        )
        resp = client.post("/api/relatorios", json={"filters": {}})
        assert resp.status_code == 201
        rel_body = resp.json()
        assert "Nenhuma solicitação" in rel_body["text"]

        with client.app.state.session_factory() as sessao:
            rel_db = sessao.scalar(
                select(RelatorioGerencial).where(RelatorioGerencial.identificador == rel_body["id"])
            )
            assert rel_db is not None
            assert rel_db.versao_prompt == VERSAO_PROMPT_RF08
            assert rel_db.modelo is None
            ev = sessao.scalar(
                select(EventoAuditoria).where(
                    EventoAuditoria.protocolo == f"relatorio:{rel_body['id']}"
                )
            )
            assert ev is not None
            assert ev.versao_prompt == VERSAO_PROMPT_RF08
            assert ev.detalhes["rf08_origem"] == "deterministico"
            assert ev.detalhes["revisao_necessaria"] is True


def test_endpoint_relatorios_persiste_modelo_quando_provedor_rf08_injetado(tmp_path):
    client, _ = _criar_cliente(tmp_path)

    class ProvedorEstruturadoAusente:
        def gerar_minuta(self, instrucao: str) -> RespostaMinutaEstruturada:
            return RespostaMinutaEstruturada(
                texto="Recorte sem movimentação registrada; encaminhar para conferência humana.",
                indicadores_referenciados={},
            )

    client.app.state.provedor_minuta = ProvedorEstruturadoAusente()
    with client:
        assert (
            client.post(
                "/api/auth/login",
                json={"email": "admin@demo.local", "password": "demo1234"},
            ).status_code
            == 200
        )
        resp = client.post("/api/relatorios", json={"filters": {}})
        assert resp.status_code == 201
        rel_body = resp.json()
        assert "conferência humana" in rel_body["text"]

        with client.app.state.session_factory() as sessao:
            rel_db = sessao.scalar(
                select(RelatorioGerencial).where(RelatorioGerencial.identificador == rel_body["id"])
            )
            assert rel_db is not None
            assert rel_db.modelo == "gpt-4o-mini"
            assert rel_db.versao_prompt == VERSAO_PROMPT_RF08


def test_tendencia_compara_dois_meses_completos_do_recorte():
    from datetime import UTC, datetime
    from backend.servicos.relatorios_rf08 import gerar_minuta_portal_rf08

    dados = _snapshot_portal_exemplo(total=4)
    dados["volume"] = [
        {"label": "2026-01-10", "count": 1},
        {"label": "2026-02-10", "count": 3},
    ]
    resultado = gerar_minuta_portal_rf08(
        dados,
        periodo_inicio=datetime(2026, 1, 1, 4, tzinfo=UTC),
        periodo_fim=datetime(2026, 3, 1, 3, 59, tzinfo=UTC),
        filtros={}, modelo="teste",
    )
    comparacao = resultado.minuta.snapshot.indicadores["comparacao_mensal"]
    assert comparacao["total_anterior"] == 1
    assert comparacao["total_atual"] == 3
    assert "aumentou" in resultado.minuta.texto
    assert "01/2026" in resultado.minuta.texto
    assert "02/2026" in resultado.minuta.texto
