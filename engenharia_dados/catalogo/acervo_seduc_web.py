# Ingestao idempotente do acervo web oficial dos servicos SEDUC-MT (COMUM + SED01 a SED10)
import json
import time
from dataclasses import dataclass
from datetime import date
from typing import Any
from urllib.parse import urlparse
from uuid import uuid4

from sqlalchemy.orm import Session

from engenharia_dados.banco.repositorios_dados import (
    RepositorioAcervoEstruturado,
    RepositorioCatalogo,
    RepositorioPipelineAuditoria,
)
from engenharia_dados.configuracao_dados import ConfiguracaoDados, carregar_configuracao_dados
from engenharia_dados.extracao.extratores import extrair_conteudo_multiformato
from engenharia_dados.extracao.validador_entrada import validar_entrada_multiformato
from engenharia_dados.storage.silo_cliente import ProtocoloStorage, calcular_sha256_bytes

TODOS_SERVICOS_SED = [
    "SED01",
    "SED02",
    "SED03",
    "SED04",
    "SED05",
    "SED06",
    "SED07",
    "SED08",
    "SED09",
    "SED10",
]

HEADERS_WEB_OFICIAL = {
    "User-Agent": (
        "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
    ),
    "Accept": "application/pdf, application/json, text/html;q=0.9, */*;q=0.8",
    "Accept-Language": "pt-BR,pt;q=0.9,en;q=0.8",
}

# Catalogo canonico deduplicado das fontes oficiais (COMUM + SED01..SED10)
CATALOGO_ACERVO_WEB_SEDUC: list[dict[str, Any]] = [
    {
        "codigo": "WEB_COMUM_01",
        "status_vigencia": "desatualizado",
        "autorizado": False,
        "titulo": "Carta de Servicos ao Usuario da SEDUC-MT",
        "orgao": "SEDUC-MT",
        "tipo": "Carta de Servicos",
        "servicos": TODOS_SERVICOS_SED,
        "url": "https://www3.seduc.mt.gov.br/documents/8125245/18170130/Carta%2Bde%2BServi%C3%A7os%2Bao%2BUsu%C3%A1rio%2Bda%2BSEDUC/d88b6df2-dd10-7b3a-ec22-cb48ea315b37",
        "finalidade": "Documento comum de referencia a todas as solicitacoes de servicos da SEDUC-MT.",
        "prioridade": 1,
    },
    {
        "codigo": "WEB_SED01_01",
        "titulo": "Sistema Matricula Web — Login e Acesso",
        "orgao": "SEDUC-MT",
        "tipo": "Portal/Sistema",
        "servicos": ["SED01"],
        "url": "https://matricula.seduc.mt.gov.br/matweb/hwgedmatriculaweblogin.aspx",
        "finalidade": "Portal oficial de acesso a solicitacao de matricula escolar na rede estadual.",
        "prioridade": 1,
    },
    {
        "codigo": "WEB_SED01_02",
        "titulo": "Manual Matricula Web 2026 — Cadastro",
        "orgao": "SEDUC-MT",
        "tipo": "Manual",
        "servicos": ["SED01"],
        "url": "https://www3.seduc.mt.gov.br/documents/d/seduc/manual-matricula-web-2026-cadastro",
        "finalidade": "Passo a passo de cadastro de usuario e responsavel no Matricula Web.",
        "prioridade": 1,
    },
    {
        "codigo": "WEB_SED01_03",
        "titulo": "Manual Matricula Web 2027 — Solicitacao de Matricula",
        "orgao": "SEDUC-MT",
        "tipo": "Manual",
        "servicos": ["SED01", "SED10"],
        "url": "https://www3.seduc.mt.gov.br/documents/d/seduc/manual_matricula_web_2027_-_solicitacao_de_matricula-1-",
        "finalidade": "Manual vigente para solicitacao de matricula escolar ciclo 2027.",
        "prioridade": 1,
    },
    {
        "codigo": "WEB_SED01_04",
        "titulo": "Diario Oficial IOMAT (Detalhe 1019746) — Normativa de Matricula",
        "orgao": "SEDUC-MT / IOMAT",
        "tipo": "Portaria",
        "servicos": ["SED01", "SED02", "SED03", "SED10"],
        "url": "https://iomat.mt.gov.br/legislacao/diario_oficial/detalhes/1019746",
        "finalidade": "Normativa oficial de matricula, transferencia, rematricula e documentacao exigida.",
        "prioridade": 1,
    },
    {
        "codigo": "WEB_SED01_05",
        "titulo": "FAQ Matricula Web SEDUC-MT",
        "orgao": "SEDUC-MT",
        "tipo": "FAQ",
        "servicos": ["SED01", "SED10"],
        "url": "https://matricula.seduc.mt.gov.br/matweb/hwmatriculaweb.aspx?8?",
        "finalidade": "Perguntas frequentes sobre matricula web e documentacao necessaria.",
        "prioridade": 1,
    },
    {
        "codigo": "WEB_SED02_01",
        "titulo": "Portal MT — Solicitar Transferencia de Estudante entre Escolas",
        "orgao": "Governo de MT / SEDUC-MT",
        "tipo": "Catalogo de Servicos",
        "servicos": ["SED02"],
        "url": "https://portal.mt.gov.br/catalog/solicitar-transferencia-de-estudante-entre-escolas-da-rede-estadual",
        "finalidade": "Requisitos, etapas e documentos para transferencia escolar na rede estadual.",
        "prioridade": 1,
    },
    {
        "codigo": "WEB_SED02_02",
        "titulo": "Lei Estadual n 7.338/2000 — Transferencia Escolar",
        "orgao": "Estado de Mato Grosso / ALMT",
        "tipo": "Lei",
        "servicos": ["SED02"],
        "url": "https://www3.seduc.mt.gov.br/documents/8125245/9121200/lei-7338-2000.pdf/c7d9409e-18d8-d243-d2b9-5d3ab2fe6364",
        "finalidade": "Base legal para transferencia escolar na rede estadual de Mato Grosso.",
        "prioridade": 1,
    },
    {
        "codigo": "WEB_SED03_01",
        "titulo": "Portal MT — Solicitar Rematricula Escolar",
        "orgao": "Governo de MT / SEDUC-MT",
        "tipo": "Catalogo de Servicos",
        "servicos": ["SED03"],
        "url": "https://portal.mt.gov.br/catalog/solicitar-rematricula-escolar",
        "finalidade": "Orientacoes oficiais para renovacao de matricula (rematricula).",
        "prioridade": 1,
    },
    {
        "codigo": "WEB_SED03_02",
        "titulo": "Decreto n 723 — Processo de Matriculas e Formacao de Turmas",
        "orgao": "Estado de Mato Grosso / SEDUC-MT",
        "tipo": "Decreto",
        "servicos": ["SED01", "SED03", "SED10"],
        "url": "https://www3.seduc.mt.gov.br/documents/8125245/23409181/DECRETO%2B723_Processo%2Bde%2Bmatr%C3%ADculas%2Be%2Bde%2Bforma%C3%A7%C3%A3o%2Bde%2Bturmas%2Bna%2BEduca%C3%A7%C3%A3o%2BB%C3%A1sica.pdf/e9c8fb89-40f3-9d8d-1c16-b481ea011b47",
        "finalidade": "Regulamentacao de matriculas, rematriculas e formacao de turmas na educacao basica.",
        "prioridade": 1,
    },
    {
        "codigo": "WEB_SED04_01",
        "titulo": "Portal MT — Solicitar Historico Escolar de Escola Estadual",
        "orgao": "Governo de MT / SEDUC-MT",
        "tipo": "Catalogo de Servicos",
        "servicos": ["SED04"],
        "url": "https://portal.mt.gov.br/catalog/solicitar-historico-escolar-de-escola-estadual",
        "finalidade": "Requisitos e canais para emissao de historico escolar.",
        "prioridade": 1,
    },
    {
        "codigo": "WEB_SED04_02",
        "titulo": "Resolucao Normativa n 018/2025 — Historico, Certificados e Diplomas",
        "orgao": "CEE-MT / SEDUC-MT",
        "tipo": "Resolucao Normativa",
        "servicos": ["SED04", "SED05", "SED06"],
        "url": "https://www3.seduc.mt.gov.br/documents/9390542/70677412/RESOLU%C3%87%C3%83O%2BNORMATIVA%2BN%C2%BA%2B018-2025-Emiss%C3%A3o%2C%2Bregistro%2Be%2B%2Bexpedi%C3%A7%C3%A3o%2Bde%2Bhist%C3%B3rico%2Bescolar%2Bde%2Bcertificados%2Be-ou%2Bdiplomas%2BGABINETE.pdf/8eaac454-8ece-db6b-867f-987985c7ded4",
        "finalidade": "Normas para emissao, registro e expedicao de historico escolar, certificados, diplomas e declaracoes.",
        "prioridade": 1,
    },
    {
        "codigo": "WEB_SED05_01",
        "titulo": "Portal MT — Solicitar Certificado de Conclusao do Ensino Medio",
        "orgao": "Governo de MT / SEDUC-MT",
        "tipo": "Catalogo de Servicos",
        "servicos": ["SED05"],
        "url": "https://portal.mt.gov.br/catalog/solicitar-certificado-de-conclusao-do-ensino-medio",
        "finalidade": "Procedimento oficial para obtencao de certificado de conclusao do ensino medio.",
        "prioridade": 1,
    },
    {
        "codigo": "WEB_SED05_02",
        "titulo": "FAQ Ouvidoria SEDUC-MT — Demandas Frequentes",
        "orgao": "SEDUC-MT / Ouvidoria",
        "tipo": "FAQ",
        "servicos": ["SED04", "SED05", "SED06"],
        "url": "https://www.transparencia.mt.gov.br/pt/web/seduc/ouvidoria/demandas-frequentes",
        "finalidade": "Perguntas frequentes da Ouvidoria sobre certificados, historicos e servicos escolares.",
        "prioridade": 1,
    },
    {
        "codigo": "WEB_SED06_01",
        "titulo": "Portal MT — Solicitar Atestado de Matricula de Escola Estadual",
        "orgao": "Governo de MT / SEDUC-MT",
        "tipo": "Catalogo de Servicos",
        "servicos": ["SED06"],
        "url": "https://portal.mt.gov.br/catalog/solicitar-atestado-de-matricula-de-escola-estadual",
        "finalidade": "Orientacoes para obtencao de atestado/declaracao de matricula.",
        "prioridade": 1,
    },
    {
        "codigo": "WEB_SED06_02",
        "titulo": "Portal MT — Solicitar Atestado de Frequencia Escolar",
        "orgao": "Governo de MT / SEDUC-MT",
        "tipo": "Catalogo de Servicos",
        "servicos": ["SED06"],
        "url": "https://portal.mt.gov.br/catalog/solicitar-atestado-de-frequencia-escolar-de-escola-estadual",
        "finalidade": "Orientacoes para obtencao de atestado/declaracao de frequencia escolar.",
        "prioridade": 1,
    },
    {
        "codigo": "WEB_SED07_01",
        "titulo": "Matricula Web — Consulta de Vagas e Localizacao de Escolas",
        "orgao": "SEDUC-MT",
        "tipo": "Portal/Sistema",
        "servicos": ["SED07"],
        "url": "https://matricula.seduc.mt.gov.br/matweb/hwmconsultavagas.aspx",
        "finalidade": "Consulta oficial de escolas por municipio, bairro, serie e disponibilidade de vagas.",
        "prioridade": 1,
    },
    {
        "codigo": "WEB_SED08_01",
        "titulo": "Resolucao CNE/CEB n 003/2025 — Diretrizes EJA",
        "orgao": "MEC / CNE",
        "tipo": "Resolucao Federal",
        "servicos": ["SED08"],
        "url": "https://www.gov.br/mec/pt-br/cne/2025/abril/rceb003_25.pdf",
        "finalidade": "Diretrizes operacionais nacionais para Educacao de Jovens e Adultos (EJA).",
        "prioridade": 1,
    },
    {
        "codigo": "WEB_SED08_02",
        "titulo": "Portaria n 066/2025 CEE-MT — Disciplina EJA EaD",
        "orgao": "CEE-MT",
        "tipo": "Portaria",
        "servicos": ["SED08"],
        "url": "https://www.cee.mt.gov.br/documents/d/cee/portaria-n-066-2025-disciplina-eja-ead-aj-3diario_oficial_2025-12-11_pag_41_42",
        "finalidade": "Regulamentacao estadual da oferta de EJA a distancia em Mato Grosso.",
        "prioridade": 1,
    },
    {
        "codigo": "WEB_SED08_03",
        "titulo": "Portal MT — Solicitar Matricula para Educacao de Jovens e Adultos",
        "orgao": "Governo de MT / SEDUC-MT",
        "tipo": "Catalogo de Servicos",
        "servicos": ["SED08"],
        "url": "https://portal.mt.gov.br/catalog/solicitar-matricula-para-educacao-de-jovens-e-adultos",
        "finalidade": "Requisitos e orientacoes para matricula na EJA na rede estadual.",
        "prioridade": 1,
    },
    {
        "codigo": "WEB_SED09_01",
        "titulo": "Resolucao Normativa n 010/2023 CEE-MT — Educacao Especial",
        "orgao": "CEE-MT",
        "tipo": "Resolucao Normativa",
        "servicos": ["SED09"],
        "url": "https://www.cee.mt.gov.br/documents/9390542/17010078/RESOLUC%C2%B8A%7EO+NORMATIVA+N%C2%BA+010-2023-CEE-MT-+Educac%C2%B8a%7Eo+Especial.pdf/67d3cbac-5c4c-05f7-3770-035efdebeee5?t=1739210624769",
        "finalidade": "Normas estaduais de Educacao Especial e Atendimento Educacional Especializado (AEE).",
        "prioridade": 1,
    },
    {
        "codigo": "WEB_SED09_02",
        "titulo": "ProEscolas SEDUC-MT — Educacao Especial (Prioridade 2)",
        "orgao": "SEDUC-MT",
        "tipo": "Portal/Programa",
        "servicos": ["SED09"],
        "url": "https://www3.seduc.mt.gov.br/proescolas?c=16790458&e=16795565",
        "finalidade": "Informacoes complementares do programa ProEscolas para Educacao Especial.",
        "prioridade": 2,
    },
    {
        "codigo": "WEB_SED09_03",
        "titulo": "Orientativo Sala de Recursos 2026 — Educacao Especial",
        "orgao": "SEDUC-MT",
        "tipo": "Orientativo",
        "servicos": ["SED09"],
        "url": "https://www3.seduc.mt.gov.br/documents/d/seduc/sala-de-recursos-_-orientativo-2026-1-",
        "finalidade": "Orientativo tecnico 2026 sobre Salas de Recursos Multifuncionais e AEE.",
        "prioridade": 1,
    },
]


FONTES_WEB_BLOQUEADAS = frozenset(
    fonte["codigo"]
    for fonte in CATALOGO_ACERVO_WEB_SEDUC
    if not fonte.get("autorizado", True) or fonte.get("status_vigencia", "vigente") != "vigente"
)


@dataclass(frozen=True)
class ResumoAcervoWeb:
    batch_id: str
    total_fontes: int
    novas_versoes: int
    duplicadas_ignoradas: int
    erros_dlq: int


def _baixar_com_retry(url: str, *, timeout: float = 60.0, max_tentativas: int = 3) -> tuple[bytes, str]:
    import httpx

    ultimo_erro: Exception | None = None
    for tentativa in range(1, max_tentativas + 1):
        try:
            resp = httpx.get(
                url,
                headers=HEADERS_WEB_OFICIAL,
                timeout=timeout,
                follow_redirects=True,
            )
            resp.raise_for_status()
            return resp.content, resp.headers.get("content-type", "")
        except Exception as exc:
            ultimo_erro = exc
            if tentativa < max_tentativas:
                time.sleep(2 * tentativa)
    assert ultimo_erro is not None
    raise ultimo_erro


def _extrair_slug_portal_mt(url: str) -> str | None:
    parsed = urlparse(url)
    if parsed.netloc != "portal.mt.gov.br":
        return None
    partes = [p for p in parsed.path.strip("/").split("/") if p]
    if len(partes) >= 2 and partes[0] == "catalog":
        return partes[-1]
    if len(partes) >= 3 and partes[0] == "app" and partes[1] == "catalog":
        return partes[-1]
    return None


def _baixar_fonte_web(url: str, *, timeout: float = 60.0) -> tuple[bytes, str, str]:
    """Baixa documento oficial; para SPA portal.mt.gov.br/catalog/<slug>, consulta API JSON /v1/catalog/<slug>/load."""
    slug = _extrair_slug_portal_mt(url)
    if slug:
        api_url = f"https://portal.mt.gov.br/v1/catalog/{slug}/load"
        try:
            conteudo, ct = _baixar_com_retry(api_url, timeout=timeout)
            json.loads(conteudo.decode("utf-8"))
            return conteudo, ct or "application/json", "json"
        except Exception:
            pass

    conteudo, ct = _baixar_com_retry(url, timeout=timeout)
    ct_lower = ct.lower()
    inicio = conteudo.lstrip()[:16]
    if inicio.startswith(b"%PDF") or "application/pdf" in ct_lower:
        return conteudo, "application/pdf", "pdf"
    if "application/json" in ct_lower or inicio.startswith((b"{", b"[")):
        try:
            json.loads(conteudo.decode("utf-8"))
            return conteudo, "application/json", "json"
        except Exception:
            pass
    return conteudo, ct or "text/html", "html"


def _calcular_hash_canonico_conteudo(conteudo: bytes, ext: str) -> str:
    """Gera hash SHA-256 estavel do conteudo semantico (evita falsas versoes por tokens CSRF/timestamps)."""
    if ext == "json":
        try:
            obj = json.loads(conteudo.decode("utf-8"))
            canonico = json.dumps(obj, sort_keys=True, ensure_ascii=False).encode("utf-8")
            return calcular_sha256_bytes(canonico)
        except Exception:
            return calcular_sha256_bytes(conteudo)

    if ext == "html":
        try:
            from bs4 import BeautifulSoup

            sopa = BeautifulSoup(conteudo.decode("utf-8", errors="replace"), "html.parser")
            for tag in sopa(["script", "style", "noscript", "input", "meta"]):
                tag.decompose()
            texto_limpo = " ".join(sopa.get_text(" ").split())
            if texto_limpo:
                return calcular_sha256_bytes(texto_limpo.encode("utf-8"))
        except Exception:
            pass
        return calcular_sha256_bytes(conteudo)

    if ext == "pdf":
        try:
            import pymupdf

            with pymupdf.open(stream=conteudo, filetype="pdf") as doc:
                texto_pdf = "\n".join(p.get_text("text").strip() for p in doc).strip()
            if len(texto_pdf) >= 50:
                return calcular_sha256_bytes(texto_pdf.encode("utf-8"))
        except Exception:
            pass
        return calcular_sha256_bytes(conteudo)

    return calcular_sha256_bytes(conteudo)


def sincronizar_catalogo_web_fontes(
    sessao: Session,
    storage: ProtocoloStorage,
    catalogo: list[dict[str, Any]],
    *,
    pipeline_nome: str = "sincronizar_acervo_web_seduc",
    origem_detalhe: str = "catalogo_web_sed01_sed10",
    extrair_elementos: bool = True,
    timeout_minimo: float = 60.0,
    config: ConfiguracaoDados | None = None,
) -> ResumoAcervoWeb:
    """Ingere de forma idempotente um catalogo de fontes web oficiais em Silo Bronze e Postgres."""
    cfg = config or carregar_configuracao_dados()
    batch_id = f"acervo-web-{uuid4().hex[:8]}"
    inicio = time.monotonic()

    repo_cat = RepositorioCatalogo(sessao)
    repo_estrut = RepositorioAcervoEstruturado(sessao)
    repo_aud = RepositorioPipelineAuditoria(sessao)

    novas_versoes = 0
    duplicadas_ignoradas = 0
    erros_dlq = 0
    hoje = date.today()
    timeout_http = max(float(cfg.pipeline_http_timeout_seconds), timeout_minimo)

    for idx, item in enumerate(catalogo, start=1):
        codigo = item["codigo"]
        url = item["url"]
        obs = item.get("observacoes") or f"Prioridade {item.get('prioridade', 1)}"

        try:
            conteudo, mime, ext = _baixar_fonte_web(url, timeout=timeout_http)
            nome_arquivo = f"{codigo}.{ext}"
            sha_bruto = calcular_sha256_bytes(conteudo)
            sha_versao = _calcular_hash_canonico_conteudo(conteudo, ext)

            fonte = repo_cat.upsert_fonte(
                codigo_documento=codigo,
                titulo=item["titulo"],
                orgao=item["orgao"],
                tipo=item["tipo"],
                formato=ext,
                url_origem=url,
                data_acesso=hoje,
                status_vigencia=item.get("status_vigencia", "vigente"),
                autorizado=bool(item.get("autorizado", True)),
                servicos_relacionados=list(item["servicos"]),
                finalidade=item["finalidade"],
                observacoes=obs,
            )

            chave_silo = f"acervo/{codigo}/{sha_versao}/{nome_arquivo}"
            armazenado = storage.enviar_se_ausente(
                cfg.bucket_bronze,
                chave_silo,
                conteudo,
                sha256_esperado=sha_bruto,
                content_type=mime,
            )

            validado = validar_entrada_multiformato(
                nome_arquivo,
                conteudo,
                tipo_mime_informado=mime,
                config=cfg,
            )
            versao_doc, criada_agora = repo_cat.registrar_versao_documento(
                fonte=fonte,
                sha256=sha_versao,
                caminho_silo=armazenado.uri_s3,
                tamanho_bytes=len(conteudo),
                metodo_extracao=validado.formato_detectado,
            )

            if not criada_agora:
                duplicadas_ignoradas += 1
                sessao.commit()
                continue

            if extrair_elementos:
                resultado = extrair_conteudo_multiformato(
                    nome_arquivo,
                    conteudo,
                    validado.formato_detectado,
                    mascarar_pii_nos_elementos=True,
                    config=cfg,
                )
                versao_doc.metodo_extracao = resultado.metodo_extracao
                versao_doc.pii_detectado = resultado.pii_detectado
                elementos_dict = [
                    {
                        "ordem": el.ordem,
                        "tipo_elemento": el.tipo_elemento,
                        "secao_hierarquia": el.secao_hierarquia,
                        "pagina": el.pagina,
                        "linha_inicio": el.linha_inicio,
                        "linha_fim": el.linha_fim,
                        "conteudo_texto": el.conteudo_texto,
                        "dados_tabela_json": el.dados_tabela_json,
                        "elemento_hash": el.elemento_hash,
                        "metadados_origem": el.metadados_origem,
                    }
                    for el in resultado.elementos
                ]
                repo_estrut.salvar_elementos_idempotente(versao_doc, elementos_dict)
            sessao.commit()
            novas_versoes += 1
            print(f"[{pipeline_nome}] ({idx}/{len(catalogo)}) {codigo} ({ext}) ok", flush=True)
        except Exception as exc:
            sessao.rollback()
            erros_dlq += 1
            repo_aud.enviar_para_dlq(
                batch_id=batch_id,
                fonte=codigo,
                caminho_bruto=url,
                etapa_falha=pipeline_nome,
                tipo_erro=type(exc).__name__,
                mensagem_erro=str(exc),
            )
            sessao.commit()

    duracao_ms = int((time.monotonic() - inicio) * 1000)
    repo_aud.registrar_execucao(
        batch_id=batch_id,
        pipeline_nome=pipeline_nome,
        ferramenta="python",
        etapa="bronze_e_acervo_estruturado",
        status="concluida" if erros_dlq == 0 else "concluida_com_dlq",
        registros_lidos=len(catalogo),
        registros_gravados=novas_versoes,
        registros_duplicados_ignorados=duplicadas_ignoradas,
        registros_erro=erros_dlq,
        duracao_ms=duracao_ms,
        detalhes={"origem": origem_detalhe},
    )
    return ResumoAcervoWeb(
        batch_id=batch_id,
        total_fontes=len(catalogo),
        novas_versoes=novas_versoes,
        duplicadas_ignoradas=duplicadas_ignoradas,
        erros_dlq=erros_dlq,
    )


def sincronizar_acervo_web_seduc(
    sessao: Session,
    storage: ProtocoloStorage,
    *,
    extrair_elementos: bool = True,
    config: ConfiguracaoDados | None = None,
) -> ResumoAcervoWeb:
    """Ingere de forma idempotente as fontes web oficiais (COMUM + SED01..SED10) em Silo Bronze e Postgres."""
    return sincronizar_catalogo_web_fontes(
        sessao,
        storage,
        CATALOGO_ACERVO_WEB_SEDUC,
        pipeline_nome="sincronizar_acervo_web_seduc",
        origem_detalhe="catalogo_web_sed01_sed10",
        extrair_elementos=extrair_elementos,
        timeout_minimo=60.0,
        config=config,
    )
