# Extrator estruturado das DREs e DME a partir da Portaria 902/2026 (DOC15) e lista de e-mails
from pathlib import Path
import re
from typing import Any
import unicodedata

from sqlalchemy.orm import Session

from engenharia_dados.banco.repositorios_dados import (
    RepositorioGold,
    RepositorioPipelineAuditoria,
)
from engenharia_dados.extracao.extratores import localizar_tabelas_pdf

# Mapeamento oficial entre sigla/nome da DRE e e-mail institucional COGER (NOVO-lista-DREs-emails.pdf)
EMAILS_DRE_OFICIAIS: dict[str, str] = {
    "ALTA FLORESTA": "atf.coger@edu.mt.gov.br",
    "BARRA DO GARCAS": "bga.coger@edu.mt.gov.br",
    "CACERES": "ccr.coger@edu.mt.gov.br",
    "CONFRESA": "cfs.coger@edu.mt.gov.br",
    "CUIABA": "cba.coger@edu.mt.gov.br",
    "METROPOLITANA": "cba.coger@edu.mt.gov.br",
    "DIAMANTINO": "dmt.coger@edu.mt.gov.br",
    "JUINA": "jna.coger@edu.mt.gov.br",
    "MATUPA": "mtp.coger@edu.mt.gov.br",
    "PONTES E LACERDA": "pla.coger@edu.mt.gov.br",
    "PRIMAVERA DO LESTE": "pvl.coger@edu.mt.gov.br",
    "RONDONOPOLIS": "roo.coger@edu.mt.gov.br",
    "SINOP": "snp.coger@edu.mt.gov.br",
    "TANGARA DA SERRA": "tga.coger@edu.mt.gov.br",
    "VARZEA GRANDE": "vzg.coger@edu.mt.gov.br",
}


def _normalizar_sem_acento(texto: str) -> str:
    nfkd = unicodedata.normalize("NFKD", texto)
    return "".join(c for c in nfkd if not unicodedata.combining(c)).upper().strip()


def _extrair_emails_do_pdf(caminho_emails_pdf: Path) -> dict[str, str]:
    import pymupdf

    encontrados = dict(EMAILS_DRE_OFICIAIS)
    if not caminho_emails_pdf.exists():
        return encontrados

    with pymupdf.open(caminho_emails_pdf) as doc:
        texto = "\n".join(p.get_text("text") for p in doc)

    dre_atual: str | None = None
    for linha in texto.splitlines():
        limpa = " ".join(linha.split())
        if not limpa:
            continue
        norm = _normalizar_sem_acento(limpa)
        for chave in EMAILS_DRE_OFICIAIS:
            if chave in norm:
                dre_atual = chave
                break
        m_email = re.search(r"([a-z]{3}\.coger@edu\.mt\.gov\.br)", limpa, re.I)
        if m_email and dre_atual:
            encontrados[dre_atual] = m_email.group(1).lower()
    return encontrados


def extrair_dres_de_portaria(diretorio_acervo: Path) -> list[dict[str, Any]]:
    """Extrai tabela do Anexo Unico da Portaria 902/2026 (DOC15 p. 47) combinando com e-mails."""
    import pymupdf

    caminho_doc15 = diretorio_acervo / "originais" / "DOC15-Portaria-902-DO-2026-11-18.pdf"
    caminho_emails = diretorio_acervo / "novos" / "NOVO-lista-DREs-emails.pdf"
    if not caminho_doc15.exists():
        raise FileNotFoundError(f"DOC15 nao encontrado em '{caminho_doc15}'.")

    emails = _extrair_emails_do_pdf(caminho_emails)
    dres: list[dict[str, Any]] = []

    with pymupdf.open(caminho_doc15) as doc:
        pagina_anexo = doc[46]  # pagina 47 (1-indexed)
        tabelas = localizar_tabelas_pdf(pagina_anexo)
        for tabela in tabelas.tables:
            for linha in tabela.extract():
                if not linha or len(linha) < 3:
                    continue
                local = " ".join((linha[0] or "").split())
                endereco = " ".join((linha[1] or "").split())
                telefone = " ".join((linha[2] or "").split())
                if not local or local.lower() == "local":
                    continue
                if not (local.startswith("DRE") or local.startswith("DME")):
                    continue

                nome_limpo = local.replace("DRE ", "").replace("DME ", "").strip()
                norm = _normalizar_sem_acento(nome_limpo)
                codigo = f"DRE_{norm.replace(' ', '_')}"
                municipio = "Cuiaba" if "METROPOLITANA" in norm else nome_limpo
                dres.append(
                    {
                        "codigo_dre": codigo[:40],
                        "nome": local[:200],
                        "municipio_sede": municipio[:120],
                        "endereco": endereco[:400],
                        "telefone": telefone[:100],
                        "email": emails.get(norm),
                        "fonte_codigo": "DOC15",
                        "vigente": True,
                    }
                )
    return dres


def gerar_dres_catalogo_oficial() -> list[dict[str, Any]]:
    """Retorna as 15 DREs/DME oficiais ja mapeadas com e-mails COGER quando DOC15 local nao esta presente."""
    dres: list[dict[str, Any]] = []
    for norm, email in EMAILS_DRE_OFICIAIS.items():
        if norm == "METROPOLITANA":
            nome = "DME Metropolitana"
            municipio = "Cuiaba"
        else:
            municipio = norm.title()
            nome = f"DRE {municipio}"
        dres.append(
            {
                "codigo_dre": f"DRE_{norm.replace(' ', '_')}"[:40],
                "nome": nome[:200],
                "municipio_sede": municipio[:120],
                "endereco": None,
                "telefone": None,
                "email": email,
                "fonte_codigo": "COGER_OFICIAL",
                "vigente": True,
            }
        )
    return dres


def popular_dim_dre(sessao: Session, diretorio_acervo: Path) -> dict[str, Any]:
    """Popula analytics_gold.dim_dre de forma idempotente (DOC15 se existir, senao catalogo oficial COGER)."""
    from uuid import uuid4
    import time

    batch_id = f"dres-{uuid4().hex[:8]}"
    inicio = time.monotonic()
    caminho_doc15 = diretorio_acervo / "originais" / "DOC15-Portaria-902-DO-2026-11-18.pdf"
    if caminho_doc15.exists():
        dres = extrair_dres_de_portaria(diretorio_acervo)
        origem = "DOC15"
    else:
        dres = gerar_dres_catalogo_oficial()
        origem = "COGER_OFICIAL"
    gravados, ignorados = RepositorioGold(sessao).upsert_dres(dres)
    RepositorioPipelineAuditoria(sessao).registrar_execucao(
        batch_id=batch_id,
        pipeline_nome="popular_dim_dre",
        ferramenta="python",
        etapa="analytics_gold",
        status="concluida",
        registros_lidos=len(dres),
        registros_gravados=gravados,
        registros_duplicados_ignorados=ignorados,
        duracao_ms=int((time.monotonic() - inicio) * 1000),
        detalhes={"origem": origem},
    )
    return {"origem": origem, "lidos": len(dres), "gravados": gravados, "ignorados": ignorados}
