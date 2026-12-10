# Coletores resilientes de fontes abertas acessiveis (CKAN MT, iCal Secretario, PNCP)
from datetime import UTC, date, datetime
import json
import time
from typing import Any
from uuid import uuid4

from sqlalchemy.orm import Session

from engenharia_dados.banco.repositorios_dados import (
    RepositorioGold,
    RepositorioPipelineAuditoria,
)
from engenharia_dados.configuracao_dados import ConfiguracaoDados, carregar_configuracao_dados
from engenharia_dados.storage.silo_cliente import ProtocoloStorage, calcular_sha256_bytes

URL_ICAL_SECRETARIO = (
    "https://calendar.google.com/calendar/ical/"
    "agenda.secretario%40edu.mt.gov.br/public/basic.ics"
)
URL_CKAN_MT = "https://dadosabertos.mt.gov.br/api/3/action/package_search"
URL_PNCP_CONTRATACOES = "https://pncp.gov.br/api/consulta/v1/contratacoes/publicacao"

CATALOGO_SERVICOS_SEDUC: list[dict[str, str]] = [
    {
        "codigo": "SED01",
        "nome": "Matricula escolar",
        "descricao": "Solicitacao de matricula em escola da rede estadual de Mato Grosso.",
        "publico_alvo": "Estudantes e responsaveis legais",
    },
    {
        "codigo": "SED02",
        "nome": "Transferencia escolar",
        "descricao": "Transferencia entre unidades escolares da rede estadual.",
        "publico_alvo": "Estudantes e responsaveis legais",
    },
    {
        "codigo": "SED03",
        "nome": "Renovacao de matricula",
        "descricao": "Rematricula de estudante ja vinculado a rede estadual.",
        "publico_alvo": "Estudantes e responsaveis legais",
    },
    {
        "codigo": "SED04",
        "nome": "Historico escolar",
        "descricao": "Emissao e orientacao para obtencao de historico escolar.",
        "publico_alvo": "Estudantes, egressos e responsaveis",
    },
    {
        "codigo": "SED05",
        "nome": "Certificado de conclusao",
        "descricao": "Obtencao de certificado de conclusao do ensino medio ou EJA.",
        "publico_alvo": "Estudantes e egressos",
    },
    {
        "codigo": "SED06",
        "nome": "Declaracao escolar",
        "descricao": "Solicitacao de declaracao de escolaridade ou frequencia.",
        "publico_alvo": "Estudantes e responsaveis legais",
    },
    {
        "codigo": "SED07",
        "nome": "Localizacao de escolas",
        "descricao": "Consulta de escolas estaduais por municipio e etapa ofertada.",
        "publico_alvo": "Cidadaos em geral",
    },
    {
        "codigo": "SED08",
        "nome": "Educacao de Jovens e Adultos (EJA)",
        "descricao": "Requisitos, unidades aplicadoras/certificadoras e ingresso na EJA.",
        "publico_alvo": "Jovens e adultos",
    },
    {
        "codigo": "SED09",
        "nome": "Educacao Especial",
        "descricao": "Orientacao sobre Atendimento Educacional Especializado (AEE).",
        "publico_alvo": "Estudantes e responsaveis legais",
    },
    {
        "codigo": "SED10",
        "nome": "Documentacao para matricula",
        "descricao": "Conferencia de requisitos e documentos exigidos para matricula.",
        "publico_alvo": "Estudantes e responsaveis legais",
    },
]


def semear_dim_servico_seduc(sessao: Session) -> int:
    """Popula a dimensao SED01-SED10 em analytics_gold de forma idempotente."""
    return RepositorioGold(sessao).upsert_servicos_seduc(CATALOGO_SERVICOS_SEDUC)


def _normalizar_dt_utc(valor: Any) -> datetime | None:
    if valor is None:
        return None
    if isinstance(valor, datetime):
        return valor.astimezone(UTC) if valor.tzinfo else valor.replace(tzinfo=UTC)
    if isinstance(valor, date):
        return datetime(valor.year, valor.month, valor.day, tzinfo=UTC)
    return None


def parsear_ical_agenda(conteudo_ics: bytes) -> list[dict[str, Any]]:
    """Extrai eventos VEVENT de um arquivo iCal para carga idempotente na Gold."""
    from icalendar import Calendar

    cal = Calendar.from_ical(conteudo_ics)
    eventos: list[dict[str, Any]] = []
    for componente in cal.walk():
        if componente.name != "VEVENT":
            continue
        uid = str(componente.get("uid", "")).strip()
        titulo = str(componente.get("summary", "")).strip()
        inicio = _normalizar_dt_utc(componente.decoded("dtstart", None))
        if not uid or not titulo or inicio is None:
            continue
        fim = _normalizar_dt_utc(componente.decoded("dtend", None))
        dtstamp = _normalizar_dt_utc(componente.decoded("dtstamp", None))
        eventos.append(
            {
                "uid": uid[:255],
                "titulo": titulo[:400],
                "inicio_utc": inicio,
                "fim_utc": fim,
                "local": str(componente.get("location", "")).strip()[:300] or None,
                "descricao": str(componente.get("description", "")).strip() or None,
                "dtstamp": dtstamp,
            }
        )
    return eventos


def coletar_agenda_secretario(
    sessao: Session,
    storage: ProtocoloStorage,
    *,
    url_ical: str = URL_ICAL_SECRETARIO,
    conteudo_override: bytes | None = None,
    config: ConfiguracaoDados | None = None,
) -> dict[str, Any]:
    """Coleta agenda publica iCal, salva na Bronze do Silo e faz UPSERT em analytics_gold."""
    import httpx

    cfg = config or carregar_configuracao_dados()
    batch_id = f"ical-{uuid4().hex[:8]}"
    inicio = time.monotonic()
    repo_aud = RepositorioPipelineAuditoria(sessao)

    try:
        if conteudo_override is not None:
            payload = conteudo_override
        else:
            resp = httpx.get(url_ical, timeout=cfg.pipeline_http_timeout_seconds, follow_redirects=True)
            resp.raise_for_status()
            payload = resp.content

        sha = calcular_sha256_bytes(payload)
        storage.enviar_se_ausente(
            cfg.bucket_bronze,
            f"agenda_secretario/{sha}/basic.ics",
            payload,
            sha256_esperado=sha,
            content_type="text/calendar",
        )
        eventos = parsear_ical_agenda(payload)
        gravados, ignorados = RepositorioGold(sessao).upsert_agenda_secretario(eventos)
        duracao_ms = int((time.monotonic() - inicio) * 1000)
        repo_aud.registrar_execucao(
            batch_id=batch_id,
            pipeline_nome="coletar_agenda_secretario",
            ferramenta="python",
            etapa="bronze_e_gold",
            status="concluida",
            registros_lidos=len(eventos),
            registros_gravados=gravados,
            registros_duplicados_ignorados=ignorados,
            duracao_ms=duracao_ms,
        )
        return {"batch_id": batch_id, "lidos": len(eventos), "gravados": gravados, "ignorados": ignorados}
    except Exception as exc:
        duracao_ms = int((time.monotonic() - inicio) * 1000)
        repo_aud.enviar_para_dlq(
            batch_id=batch_id,
            fonte="agenda_secretario_ical",
            caminho_bruto=url_ical,
            etapa_falha="coleta_http_ou_parse",
            tipo_erro=type(exc).__name__,
            mensagem_erro=str(exc),
        )
        repo_aud.registrar_execucao(
            batch_id=batch_id,
            pipeline_nome="coletar_agenda_secretario",
            ferramenta="python",
            etapa="bronze_e_gold",
            status="falha",
            registros_erro=1,
            duracao_ms=duracao_ms,
            erro=str(exc),
        )
        raise


def coletar_ckan_mt(
    sessao: Session,
    storage: ProtocoloStorage,
    *,
    query: str = "seduc",
    config: ConfiguracaoDados | None = None,
) -> dict[str, Any]:
    """Coleta catalogo e recursos da API CKAN Dados Abertos MT para Silo Bronze."""
    import httpx

    cfg = config or carregar_configuracao_dados()
    batch_id = f"ckan-{uuid4().hex[:8]}"
    inicio = time.monotonic()
    repo_aud = RepositorioPipelineAuditoria(sessao)

    try:
        resp = httpx.get(
            URL_CKAN_MT,
            params={"q": query, "rows": 50},
            timeout=cfg.pipeline_http_timeout_seconds,
        )
        resp.raise_for_status()
        catalogo = resp.json()
        payload_catalogo = json.dumps(catalogo, ensure_ascii=False, indent=2).encode("utf-8")
        sha_cat = calcular_sha256_bytes(payload_catalogo)
        storage.enviar_se_ausente(
            cfg.bucket_bronze,
            f"ckan_mt/catalogo/{sha_cat}/package_search_{query}.json",
            payload_catalogo,
            sha256_esperado=sha_cat,
            content_type="application/json",
        )

        pacotes = catalogo.get("result", {}).get("results", [])
        recursos_baixados = 0
        ignorados = 0
        erros = 0

        for pacote in pacotes:
            for recurso in pacote.get("resources", []):
                url_rec = recurso.get("url")
                fmt = (recurso.get("format") or "bin").lower()
                if not url_rec or fmt not in ("csv", "xlsx", "json", "pdf"):
                    continue
                try:
                    r_rec = httpx.get(
                        url_rec,
                        timeout=cfg.pipeline_http_timeout_seconds,
                        follow_redirects=True,
                    )
                    r_rec.raise_for_status()
                    sha_rec = calcular_sha256_bytes(r_rec.content)
                    res_silo = storage.enviar_se_ausente(
                        cfg.bucket_bronze,
                        f"ckan_mt/recursos/{pacote.get('name', 'pacote')}/{sha_rec}.{fmt}",
                        r_rec.content,
                        sha256_esperado=sha_rec,
                    )
                    if res_silo.ja_existia:
                        ignorados += 1
                    else:
                        recursos_baixados += 1
                except Exception as rec_exc:
                    erros += 1
                    repo_aud.enviar_para_dlq(
                        batch_id=batch_id,
                        fonte="ckan_mt",
                        caminho_bruto=url_rec,
                        formato=fmt,
                        etapa_falha="download_recurso_ckan",
                        tipo_erro=type(rec_exc).__name__,
                        mensagem_erro=str(rec_exc),
                    )

        duracao_ms = int((time.monotonic() - inicio) * 1000)
        repo_aud.registrar_execucao(
            batch_id=batch_id,
            pipeline_nome="coletar_ckan_mt",
            ferramenta="python",
            etapa="bronze_ckan",
            status="concluida" if erros == 0 else "concluida_com_dlq",
            registros_lidos=len(pacotes),
            registros_gravados=recursos_baixados,
            registros_duplicados_ignorados=ignorados,
            registros_erro=erros,
            duracao_ms=duracao_ms,
        )
        return {
            "batch_id": batch_id,
            "pacotes": len(pacotes),
            "baixados": recursos_baixados,
            "ignorados": ignorados,
            "erros": erros,
        }
    except Exception as exc:
        duracao_ms = int((time.monotonic() - inicio) * 1000)
        repo_aud.enviar_para_dlq(
            batch_id=batch_id,
            fonte="ckan_mt",
            caminho_bruto=URL_CKAN_MT,
            etapa_falha="consulta_catalogo_ckan",
            tipo_erro=type(exc).__name__,
            mensagem_erro=str(exc),
        )
        repo_aud.registrar_execucao(
            batch_id=batch_id,
            pipeline_nome="coletar_ckan_mt",
            ferramenta="python",
            etapa="bronze_ckan",
            status="falha",
            registros_erro=1,
            duracao_ms=duracao_ms,
            erro=str(exc),
        )
        return {"batch_id": batch_id, "erro": str(exc)}


def coletar_pncp_seduc(
    sessao: Session,
    storage: ProtocoloStorage,
    *,
    cnpj: str = "03507415000810",
    data_inicial: str = "20260101",
    data_final: str = "20261231",
    config: ConfiguracaoDados | None = None,
) -> dict[str, Any]:
    """Consulta contratacoes publicadas no PNCP com resiliencia a timeouts e DLQ (RF12)."""
    import httpx

    cfg = config or carregar_configuracao_dados()
    batch_id = f"pncp-{uuid4().hex[:8]}"
    inicio = time.monotonic()
    repo_aud = RepositorioPipelineAuditoria(sessao)

    try:
        resp = httpx.get(
            URL_PNCP_CONTRATACOES,
            params={
                "dataInicial": data_inicial,
                "dataFinal": data_final,
                "cnpj": cnpj,
                "pagina": 1,
                "tamanhoPagina": 50,
            },
            timeout=cfg.pipeline_http_timeout_seconds,
        )
        resp.raise_for_status()
        dados = resp.json()
        payload = json.dumps(dados, ensure_ascii=False).encode("utf-8")
        sha = calcular_sha256_bytes(payload)
        storage.enviar_se_ausente(
            cfg.bucket_bronze,
            f"pncp/{cnpj}/{sha}/contratacoes.json",
            payload,
            sha256_esperado=sha,
            content_type="application/json",
        )

        itens_brutos = dados.get("data", []) if isinstance(dados, dict) else []
        normalizados: list[dict[str, Any]] = []
        for row in itens_brutos:
            ctrl = str(row.get("numeroControlePNCP", "")).strip()
            if not ctrl:
                continue
            objeto = str(row.get("objetoCompra", "")).strip()
            ano = int(row.get("anoCompra") or 2026)
            valor_est = row.get("valorTotalEstimado")
            row_hash = calcular_sha256_bytes(
                json.dumps(row, sort_keys=True, default=str).encode("utf-8")
            )
            normalizados.append(
                {
                    "numero_controle_pncp": ctrl,
                    "ano_compra": ano,
                    "modalidade": row.get("modalidadeNome"),
                    "objeto": objeto or "Sem descricao",
                    "valor_estimado": valor_est,
                    "situacao": row.get("situacaoCompraNome"),
                    "data_publicacao": (
                        date.fromisoformat(row["dataPublicacaoPncp"][:10])
                        if row.get("dataPublicacaoPncp")
                        else None
                    ),
                    "data_atualizacao": datetime.now(UTC),
                    "row_hash": row_hash,
                }
            )

        gravados, ignorados = RepositorioGold(sessao).upsert_contratacoes_pncp(normalizados)
        duracao_ms = int((time.monotonic() - inicio) * 1000)
        repo_aud.registrar_execucao(
            batch_id=batch_id,
            pipeline_nome="coletar_pncp_seduc",
            ferramenta="python",
            etapa="bronze_e_gold",
            status="concluida",
            registros_lidos=len(normalizados),
            registros_gravados=gravados,
            registros_duplicados_ignorados=ignorados,
            duracao_ms=duracao_ms,
        )
        return {"batch_id": batch_id, "lidos": len(normalizados), "gravados": gravados, "ignorados": ignorados}
    except Exception as exc:
        duracao_ms = int((time.monotonic() - inicio) * 1000)
        repo_aud.enviar_para_dlq(
            batch_id=batch_id,
            fonte="pncp_api",
            caminho_bruto=f"{URL_PNCP_CONTRATACOES}?cnpj={cnpj}",
            etapa_falha="coleta_pncp",
            tipo_erro=type(exc).__name__,
            mensagem_erro=str(exc),
        )
        repo_aud.registrar_execucao(
            batch_id=batch_id,
            pipeline_nome="coletar_pncp_seduc",
            ferramenta="python",
            etapa="bronze_e_gold",
            status="falha",
            registros_erro=1,
            duracao_ms=duracao_ms,
            erro=str(exc),
        )
        return {"batch_id": batch_id, "erro": str(exc)}
