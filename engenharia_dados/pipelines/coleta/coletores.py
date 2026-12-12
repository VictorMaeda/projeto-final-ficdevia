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
URL_PNCP_SEARCH = "https://pncp.gov.br/api/search/"
URL_PNCP_CONTRATACOES = URL_PNCP_SEARCH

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
    max_paginas: int = 10,
    tamanho_pagina: int = 50,
    config: ConfiguracaoDados | None = None,
) -> dict[str, Any]:
    """Consulta contratacoes publicadas pela SEDUC-MT no PNCP (/api/search/) com paginacao, idempotencia e DLQ."""
    import httpx

    cfg = config or carregar_configuracao_dados()
    batch_id = f"pncp-{uuid4().hex[:8]}"
    inicio = time.monotonic()
    repo_aud = RepositorioPipelineAuditoria(sessao)
    headers = {
        "User-Agent": (
            "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
            "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
        ),
        "Accept": "application/json",
    }

    try:
        itens_brutos: list[dict[str, Any]] = []
        total_reportado: int | None = None
        paginas_lidas = 0

        for pagina in range(1, max_paginas + 1):
            resp = None
            ultimo_erro: Exception | None = None
            for tentativa in range(1, 4):
                try:
                    resp = httpx.get(
                        URL_PNCP_SEARCH,
                        params={
                            "q": cnpj,
                            "tipos_documento": "edital",
                            "ordenacao": "-data",
                            "pagina": pagina,
                            "tam_pagina": tamanho_pagina,
                        },
                        headers=headers,
                        timeout=max(float(cfg.pipeline_http_timeout_seconds), 30.0),
                        follow_redirects=True,
                    )
                    resp.raise_for_status()
                    ultimo_erro = None
                    break
                except Exception as exc:
                    ultimo_erro = exc
                    if tentativa < 3:
                        time.sleep(2 * tentativa)
            if ultimo_erro is not None or resp is None:
                raise ultimo_erro or RuntimeError("Falha ao consultar API PNCP.")

            dados_pag = resp.json()
            if total_reportado is None and isinstance(dados_pag, dict):
                total_reportado = dados_pag.get("total")
            lote = dados_pag.get("items", []) if isinstance(dados_pag, dict) else []
            if not lote:
                break
            paginas_lidas += 1
            itens_brutos.extend(lote)
            if len(lote) < tamanho_pagina or (
                total_reportado is not None and len(itens_brutos) >= int(total_reportado)
            ):
                break

        # Filtra estritamente contratacoes do CNPJ da SEDUC-MT
        itens_seduc = [
            row
            for row in itens_brutos
            if str(row.get("orgao_cnpj") or "").strip() == cnpj
        ]

        payload = json.dumps(
            {"cnpj": cnpj, "total": len(itens_seduc), "items": itens_seduc},
            ensure_ascii=False,
        ).encode("utf-8")
        sha = calcular_sha256_bytes(payload)
        storage.enviar_se_ausente(
            cfg.bucket_bronze,
            f"pncp/{cnpj}/{sha}/contratacoes.json",
            payload,
            sha256_esperado=sha,
            content_type="application/json",
        )

        vistos: set[str] = set()
        normalizados: list[dict[str, Any]] = []
        for row in itens_seduc:
            ctrl = str(
                row.get("numero_controle_pncp") or row.get("numeroControlePNCP") or ""
            ).strip()
            if not ctrl or ctrl in vistos:
                continue
            vistos.add(ctrl)

            objeto = str(
                row.get("description") or row.get("title") or row.get("objetoCompra") or ""
            ).strip()
            try:
                ano = int(row.get("ano") or row.get("anoCompra") or 2026)
            except (TypeError, ValueError):
                ano = 2026

            valor_est = row.get("valor_total_estimado")
            if valor_est is None:
                valor_est = row.get("valor_global")
            if valor_est is None:
                valor_est = row.get("valor_total_homologado")
            if valor_est is None:
                valor_est = row.get("valorTotalEstimado")

            pub_raw = row.get("data_publicacao_pncp") or row.get("dataPublicacaoPncp")
            data_pub = None
            if pub_raw and isinstance(pub_raw, str) and len(pub_raw) >= 10:
                try:
                    data_pub = date.fromisoformat(pub_raw[:10])
                except ValueError:
                    data_pub = None

            row_hash = calcular_sha256_bytes(
                json.dumps(row, sort_keys=True, default=str).encode("utf-8")
            )
            normalizados.append(
                {
                    "numero_controle_pncp": ctrl[:120],
                    "ano_compra": ano,
                    "modalidade": (
                        str(row.get("modalidade_licitacao_nome") or row.get("modalidadeNome") or "")[:120]
                        or None
                    ),
                    "objeto": objeto or "Sem descricao",
                    "valor_estimado": valor_est,
                    "situacao": (
                        str(row.get("situacao_nome") or row.get("situacaoCompraNome") or "")[:80]
                        or None
                    ),
                    "data_publicacao": data_pub,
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
            detalhes={"paginas_lidas": paginas_lidas, "total_api": total_reportado},
        )
        return {
            "batch_id": batch_id,
            "paginas": paginas_lidas,
            "lidos": len(normalizados),
            "gravados": gravados,
            "ignorados": ignorados,
        }
    except Exception as exc:
        duracao_ms = int((time.monotonic() - inicio) * 1000)
        repo_aud.enviar_para_dlq(
            batch_id=batch_id,
            fonte="pncp_api",
            caminho_bruto=f"{URL_PNCP_SEARCH}?q={cnpj}",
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
