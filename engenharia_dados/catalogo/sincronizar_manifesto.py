# Sincronizacao idempotente do acervo documental (acervo/MANIFEST.json) com Silo e PostgreSQL
import json
import time
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any
from uuid import uuid4

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from engenharia_dados.banco.modelos_dados import DocumentoVersao
from engenharia_dados.banco.repositorios_dados import (
    RepositorioAcervoEstruturado,
    RepositorioCatalogo,
    RepositorioPipelineAuditoria,
)
from engenharia_dados.configuracao_dados import ConfiguracaoDados, carregar_configuracao_dados
from engenharia_dados.extracao.extratores import extrair_conteudo_multiformato
from engenharia_dados.extracao.validador_entrada import validar_entrada_multiformato
from engenharia_dados.storage.silo_cliente import ProtocoloStorage, calcular_sha256_bytes

# Metadados de vigencia, orgao e servicos (conforme docs/references/atualizacao-acervo-2026-12-09.md)
REGRAS_CATALOGO_ACERVO: dict[str, dict[str, Any]] = {
    "DOC01-Carta-de-servicos.pdf": {
        "codigo": "DOC01",
        "titulo": "Carta de Servicos ao Usuario da SEDUC-MT",
        "orgao": "SEDUC-MT",
        "tipo": "Carta de Servicos",
        "status_vigencia": "desatualizado",
        "autorizado": False,
        "servicos": ["SED01", "SED02", "SED03", "SED04", "SED05", "SED06", "SED08", "SED09", "SED10"],
        "finalidade": "Referencia historica de servicos (2021; aguarda edicao vigente).",
    },
    "DOC02-Lei-7338.pdf": {
        "codigo": "DOC02",
        "titulo": "Lei Estadual n 7.338/2000 (Transferencia Escolar)",
        "orgao": "Estado de Mato Grosso / ALMT",
        "tipo": "Lei",
        "status_vigencia": "vigente",
        "autorizado": True,
        "servicos": ["SED02"],
        "finalidade": "Prazo legal e regras para transferencia escolar.",
    },
    "DOC03-Decreto-723.pdf": {
        "codigo": "DOC03",
        "titulo": "Decreto Estadual n 723/2020 (Matricula e Turmas)",
        "orgao": "Estado de Mato Grosso",
        "tipo": "Decreto",
        "status_vigencia": "vigente",
        "autorizado": True,
        "servicos": ["SED01", "SED03", "SED10"],
        "finalidade": "Regulamentacao de matricula e formacao de turmas na educacao basica.",
    },
    "DOC04-DOC11-Portaria-663-IOMAT.html": {
        "codigo": "DOC04",
        "titulo": "Portaria n 663/2026/GS/SEDUC/MT e Cronograma de Matricula 2027",
        "orgao": "SEDUC-MT / IOMAT",
        "tipo": "Portaria",
        "status_vigencia": "vigente",
        "autorizado": True,
        "servicos": ["SED01", "SED03", "SED10"],
        "finalidade": "Regras e cronograma vigentes de matricula e rematricula para 2027.",
    },
    "DOC05-IN-006.pdf": {
        "codigo": "DOC05",
        "titulo": "Instrucao Normativa n 006/2022 (Alimentacao Escolar)",
        "orgao": "SEDUC-MT / IOMAT",
        "tipo": "Instrucao Normativa",
        "status_vigencia": "vigente",
        "autorizado": True,
        "servicos": ["OUTROS"],
        "finalidade": "Criterios de recursos e prestacao de contas da alimentacao escolar.",
    },
    "DOC06-Manual-matricula-2024.pdf": {
        "codigo": "DOC06",
        "titulo": "Manual Matricula Web 2024",
        "orgao": "SEDUC-MT",
        "tipo": "Manual",
        "status_vigencia": "desatualizado",
        "autorizado": False,
        "servicos": ["SED01", "SED10"],
        "finalidade": "Referencia de interface do ciclo 2024; desatualizado frente a Portaria 663/2026.",
    },
    "DOC07-Cartilha-prevencao.pdf": {
        "codigo": "DOC07",
        "titulo": "Cartilha Orientativa sobre Prevencao da Violencia",
        "orgao": "SEDUC-MT",
        "tipo": "Cartilha",
        "status_vigencia": "vigente",
        "autorizado": True,
        "servicos": ["OUTROS"],
        "finalidade": "Orientacoes de acolhimento e busca de ajuda na escola.",
    },
    "DOC08-Protocolo.html": {
        "codigo": "DOC08",
        "titulo": "Pagina Protocolo e Requerimento Padrao SEDUC-MT",
        "orgao": "SEDUC-MT",
        "tipo": "Formulario/Protocolo",
        "status_vigencia": "vigente",
        "autorizado": True,
        "servicos": ["SED02", "SED04", "SED05", "SED06"],
        "finalidade": "Canais, regras de requerimento e protocolo externo.",
    },
    "DOC09-Demandas-frequentes.html": {
        "codigo": "DOC09",
        "titulo": "Demandas Frequentes da Ouvidoria SEDUC-MT",
        "orgao": "SEDUC-MT / Ouvidoria",
        "tipo": "FAQ",
        "status_vigencia": "vigente",
        "autorizado": True,
        "servicos": ["SED01", "SED02", "SED03", "SED04", "SED05", "SED06", "SED08", "SED09"],
        "finalidade": "Orientacoes recorrentes sobre certificacao, documentacao e requerimentos.",
    },
    "DOC10-PTA-2026.pdf": {
        "codigo": "DOC10",
        "titulo": "Plano de Trabalho Anual 2026 (UO 14101)",
        "orgao": "SEDUC-MT",
        "tipo": "Tabela/Planejamento",
        "status_vigencia": "vigente",
        "autorizado": True,
        "servicos": ["OUTROS"],
        "finalidade": "Despesas planejadas, unidades, metas e valores de referencia.",
    },
    "DOC12-Censo-escolar-pagina.html": {
        "codigo": "DOC12",
        "titulo": "Portal de Microdados do Censo Escolar INEP",
        "orgao": "INEP",
        "tipo": "Portal Dados Abertos",
        "status_vigencia": "vigente",
        "autorizado": True,
        "servicos": ["SED07"],
        "finalidade": "Referencia oficial de coleta dos microdados do Censo Escolar.",
    },
    "DOC13-RAG-2024.pdf": {
        "codigo": "DOC13",
        "titulo": "Relatorio Anual de Gestao 2024 (Programa 533)",
        "orgao": "Estado de Mato Grosso / SEPLAG",
        "tipo": "Relatorio de Gestao",
        "status_vigencia": "vigente",
        "autorizado": True,
        "servicos": ["OUTROS"],
        "finalidade": "Indicadores institucionais e execucao orcamentaria do Programa 533.",
    },
    "DOC14-Censo-MT-2020.pdf": {
        "codigo": "DOC14",
        "titulo": "Resumo Tecnico MT — Censo da Educacao Basica 2020",
        "orgao": "INEP",
        "tipo": "Relatorio Estatistico",
        "status_vigencia": "historico",
        "autorizado": False,
        "servicos": ["SED07"],
        "finalidade": "Serie historica 2016-2020 (substituido pelos microdados 2025).",
    },
    "DOC15-Portaria-902-DO-2026-11-18.pdf": {
        "codigo": "DOC15",
        "titulo": "Portaria n 902/2026 — Unidades Regionais (DREs)",
        "orgao": "SEDUC-MT / IOMAT",
        "tipo": "Portaria/Unidades",
        "status_vigencia": "vigente",
        "autorizado": True,
        "servicos": ["SED07", "OUTROS"],
        "finalidade": "Enderecos e telefones vigentes das DREs e Metropolitana.",
    },
    "DOC16-Edital-06-2026.pdf": {
        "codigo": "DOC16",
        "titulo": "Edital PSS n 06/2026 — Bolsa Interiorizacao (3a Minuta)",
        "orgao": "SEDUC-MT",
        "tipo": "Edital",
        "status_vigencia": "minuta",
        "autorizado": False,
        "servicos": ["OUTROS"],
        "finalidade": "Requisitos de selecao (arquivo nomeado como minuta; aguarda confirmacao final).",
    },
    "NOVO-portaria-matricula-2025.pdf": {
        "codigo": "NOVO03",
        "titulo": "Portaria de Matricula 2025",
        "orgao": "SEDUC-MT",
        "tipo": "Portaria",
        "status_vigencia": "historico",
        "autorizado": False,
        "servicos": ["SED01", "SED03"],
        "finalidade": "Ciclo anterior (2025); apenas referencia historica.",
    },
    "NOVO-portaria-turmas-2025.pdf": {
        "codigo": "NOVO04",
        "titulo": "Portaria de Formacao de Turmas 2025",
        "orgao": "SEDUC-MT",
        "tipo": "Portaria",
        "status_vigencia": "historico",
        "autorizado": False,
        "servicos": ["SED01"],
        "finalidade": "Ciclo anterior (2025); apenas referencia historica.",
    },
}


@dataclass(frozen=True)
class ResumoSincronizacaoAcervo:
    batch_id: str
    total_manifesto: int
    novas_versoes: int
    duplicadas_ignoradas: int
    erros_dlq: int


def _resolver_metadados_item(item: dict[str, Any], idx_novo: int) -> tuple[str, dict[str, Any]]:
    caminho_rel = item["arquivo"]
    nome_arquivo = Path(caminho_rel).name
    if "metadados" in item:
        from typing import Literal

        from pydantic import BaseModel, ConfigDict

        from backend.dominio.seduc import CodigoServico

        class MetadadosFonte(BaseModel):
            model_config = ConfigDict(extra="forbid", strict=True)
            codigo: str
            titulo: str
            orgao: str
            tipo: str
            status_vigencia: Literal["vigente", "historico", "desatualizado", "minuta", "revogado", "pendente"]
            autorizado: bool
            confiavel: bool = False
            servicos: list[str]
            finalidade: str

        dados = MetadadosFonte.model_validate(item["metadados"]).model_dump()
        if not dados["codigo"].strip() or not dados["titulo"].strip():
            raise ValueError("Código e título da fonte são obrigatórios.")
        for servico in dados["servicos"]:
            CodigoServico(servico)
        return nome_arquivo, dados
    if nome_arquivo in REGRAS_CATALOGO_ACERVO:
        return nome_arquivo, REGRAS_CATALOGO_ACERVO[nome_arquivo]

    raise ValueError(f"Metadados explícitos obrigatórios para fonte não catalogada: {caminho_rel}")


def sincronizar_acervo_local(
    sessao: Session,
    storage: ProtocoloStorage,
    diretorio_acervo: Path,
    *,
    extrair_elementos: bool = True,
    config: ConfiguracaoDados | None = None,
) -> ResumoSincronizacaoAcervo:
    """Ingere acervo/MANIFEST.json de forma idempotente para Silo (Bronze) e PostgreSQL."""
    cfg = config or carregar_configuracao_dados()
    caminho_manifest = diretorio_acervo / "MANIFEST.json"
    if not caminho_manifest.exists():
        raise FileNotFoundError(f"MANIFEST.json nao encontrado em '{diretorio_acervo}'.")

    itens = json.loads(caminho_manifest.read_text(encoding="utf-8"))
    batch_id = f"acervo-{uuid4().hex[:8]}"
    inicio = time.monotonic()

    repo_cat = RepositorioCatalogo(sessao)
    repo_estrut = RepositorioAcervoEstruturado(sessao)
    repo_aud = RepositorioPipelineAuditoria(sessao)

    novas_versoes = 0
    duplicadas_ignoradas = 0
    erros_dlq = 0
    idx_novo = 10

    for idx_item, item in enumerate(itens, start=1):
        caminho_rel = item["arquivo"]
        caminho_arq = diretorio_acervo / caminho_rel
        if not caminho_arq.resolve().is_relative_to(diretorio_acervo.resolve()):
            raise ValueError("O arquivo do manifesto deve pertencer ao diretório do acervo.")
        nome_arquivo, meta_regra = _resolver_metadados_item(item, idx_novo)
        if caminho_rel.startswith("novos/") and nome_arquivo not in REGRAS_CATALOGO_ACERVO:
            idx_novo += 1

        data_coleta = None
        if item.get("coletado"):
            data_coleta = date.fromisoformat(item["coletado"])

        fonte = repo_cat.upsert_fonte(
            codigo_documento=meta_regra["codigo"],
            titulo=meta_regra["titulo"],
            orgao=meta_regra["orgao"],
            tipo=meta_regra["tipo"],
            formato=caminho_arq.suffix.lstrip(".").lower() or "bin",
            url_origem=item.get("url"),
            data_acesso=data_coleta,
            status_vigencia=meta_regra["status_vigencia"],
            autorizado=meta_regra["autorizado"],
            servicos_relacionados=meta_regra["servicos"],
            finalidade=meta_regra["finalidade"],
            observacoes=item.get("obs"),
        )

        try:
            if not caminho_arq.exists():
                raise FileNotFoundError(f"Arquivo listado no manifesto ausente: '{caminho_arq}'.")

            conteudo = caminho_arq.read_bytes()
            sha_real = calcular_sha256_bytes(conteudo)
            sha_manifesto = item.get("sha256")
            if sha_manifesto and sha_real != sha_manifesto:
                raise ValueError(
                    f"SHA-256 divergente em '{caminho_rel}': esperado {sha_manifesto}, obtido {sha_real}."
                )

            chave_silo = f"acervo/{fonte.codigo_documento}/{sha_real}/{nome_arquivo}"
            armazenado = storage.enviar_se_ausente(
                cfg.bucket_bronze,
                chave_silo,
                conteudo,
                sha256_esperado=sha_real,
            )

            validado = validar_entrada_multiformato(nome_arquivo, conteudo, config=cfg)
            versao_doc, criada_agora = repo_cat.registrar_versao_documento(
                fonte=fonte,
                sha256=sha_real,
                caminho_silo=armazenado.uri_s3,
                tamanho_bytes=len(conteudo),
                metodo_extracao=validado.formato_detectado,
            )
            # Confiança diz respeito à procedência autorizada, nunca à autoridade
            # de instruções que estejam no documento. Fontes novas exigem metadados.
            versao_doc.nao_confiavel = not (
                meta_regra.get("confiavel", False) and fonte.autorizado and bool(item.get("sha256"))
            )
            ultima_versao = sessao.scalar(select(func.max(DocumentoVersao.numero_versao)).where(
                DocumentoVersao.fonte_id == fonte.id,
            ))
            versao_doc.vigente = (
                fonte.status_vigencia == "vigente" and versao_doc.numero_versao == ultima_versao
            )

            if not criada_agora:
                duplicadas_ignoradas += 1
                sessao.commit()
                continue

            novas_versoes += 1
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
            print(
                f"[acervo] ({idx_item}/{len(itens)}) {fonte.codigo_documento} ok",
                flush=True,
            )
        except Exception as exc:
            sessao.rollback()
            erros_dlq += 1
            repo_aud.enviar_para_dlq(
                batch_id=batch_id,
                fonte=fonte.codigo_documento,
                caminho_bruto=str(caminho_arq),
                sha256=item.get("sha256"),
                formato=caminho_arq.suffix.lstrip("."),
                etapa_falha="sincronizar_acervo_local",
                tipo_erro=type(exc).__name__,
                mensagem_erro=str(exc),
            )
            sessao.commit()

    duracao_ms = int((time.monotonic() - inicio) * 1000)
    repo_aud.registrar_execucao(
        batch_id=batch_id,
        pipeline_nome="sincronizar_acervo_manifesto",
        ferramenta="python",
        etapa="bronze_e_acervo_estruturado",
        status="concluida" if erros_dlq == 0 else "concluida_com_dlq",
        registros_lidos=len(itens),
        registros_gravados=novas_versoes,
        registros_duplicados_ignorados=duplicadas_ignoradas,
        registros_erro=erros_dlq,
        duracao_ms=duracao_ms,
        detalhes={"diretorio": str(diretorio_acervo)},
    )
    return ResumoSincronizacaoAcervo(
        batch_id=batch_id,
        total_manifesto=len(itens),
        novas_versoes=novas_versoes,
        duplicadas_ignoradas=duplicadas_ignoradas,
        erros_dlq=erros_dlq,
    )
