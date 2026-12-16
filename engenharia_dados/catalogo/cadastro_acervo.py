"""Cadastro unitário de documentos oficiais no acervo e vetorização RF05."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
import json
from pathlib import Path
import re
from typing import Any, Literal
from uuid import uuid4

from sqlalchemy import inspect
from sqlalchemy.orm import Session

from engenharia_dados.banco.repositorios_dados import (
    RepositorioAcervoEstruturado,
    RepositorioCatalogo,
)
from engenharia_dados.configuracao_dados import ConfiguracaoDados, carregar_configuracao_dados
from engenharia_dados.extracao.extratores import extrair_conteudo_multiformato
from engenharia_dados.extracao.validador_entrada import (
    ErroValidacaoEntrada,
    validar_entrada_multiformato,
)
from engenharia_dados.recuperacao.contratos_embeddings import ProvedorEmbeddings
from engenharia_dados.recuperacao.pipeline_local import indexar_versao
from engenharia_dados.recuperacao.provedor_embeddings import ProvedorOpenAIEmbeddings
from engenharia_dados.recuperacao.repositorio_embeddings import RepositorioEmbeddings
from engenharia_dados.storage.silo_cliente import ProtocoloStorage

_RE_CODIGO = re.compile(r"^[A-Z0-9][A-Z0-9._-]{1,49}$")


@dataclass(frozen=True)
class DadosCadastroAcervo:
    titulo: str
    codigo_documento: str = ""
    orgao: str = "SEDUC-MT"
    tipo: str = "Documento Oficial"
    servicos_relacionados: tuple[str, ...] = ()
    finalidade: str = ""
    url_origem: str | None = None
    observacoes: str | None = None


@dataclass(frozen=True)
class ResultadoIngestaoAcervo:
    codigo_documento: str
    fonte_id: int
    versao_documento_id: int
    numero_versao: int
    criada_agora: bool
    elementos_gravados: int
    caminho_silo: str
    sha256: str
    formato: str


@dataclass(frozen=True)
class ResultadoVetorizacaoAcervo:
    status: Literal["indexado", "pendente"]
    modelo_codigo: str
    dimensoes: int
    chunks: int = 0
    trechos: int = 0
    embeddings_inseridos: int = 0
    embeddings_ja_persistidos: int = 0
    indice_vetorial: str = "nao_executado"
    motivo: str | None = None

    def como_dict(self) -> dict[str, Any]:
        return {
            "status": self.status,
            "modelo_codigo": self.modelo_codigo,
            "dimensoes": self.dimensoes,
            "chunks": self.chunks,
            "trechos": self.trechos,
            "embeddings_inseridos": self.embeddings_inseridos,
            "embeddings_ja_persistidos": self.embeddings_ja_persistidos,
            "indice_vetorial": self.indice_vetorial,
            "motivo": self.motivo,
        }


def normalizar_codigo_documento(codigo: str | None) -> str:
    """Valida o código informado ou gera um identificador institucional único."""
    limpo = (codigo or "").strip().upper().replace(" ", "-")
    if not limpo:
        return f"DOC-{date.today().strftime('%Y%m%d')}-{uuid4().hex[:6].upper()}"
    if not _RE_CODIGO.fullmatch(limpo):
        raise ErroValidacaoEntrada(
            "Código do documento inválido. Use de 2 a 50 caracteres (letras, números, '.', '_' ou '-')."
        )
    return limpo


def normalizar_servicos(servicos: Sequence[str] | str | None) -> tuple[str, ...]:
    """Converte entrada textual ou lista em códigos de serviços normalizados."""
    if servicos is None:
        return ()
    brutos: list[str] = []
    if isinstance(servicos, str):
        texto = servicos.strip()
        if not texto:
            return ()
        if texto.startswith("["):
            try:
                carregado = json.loads(texto)
                if isinstance(carregado, list):
                    brutos = [str(item) for item in carregado]
                else:
                    brutos = [texto]
            except json.JSONDecodeError:
                brutos = texto.split(",")
        else:
            brutos = texto.split(",")
    else:
        brutos = [str(item) for item in servicos]

    vistos: set[str] = set()
    resultado: list[str] = []
    for item in brutos:
        codigo = item.strip().upper()
        if codigo and codigo not in vistos:
            vistos.add(codigo)
            resultado.append(codigo[:20])
    return tuple(resultado)


def cadastrar_documento_acervo(
    sessao: Session,
    storage: ProtocoloStorage,
    *,
    nome_arquivo: str,
    conteudo: bytes,
    dados: DadosCadastroAcervo,
    tipo_mime: str | None = None,
    config: ConfiguracaoDados | None = None,
) -> ResultadoIngestaoAcervo:
    """Valida, extrai, armazena no Silo e persiste fonte, versão e elementos do acervo.

    Não realiza ``commit`` nem ``rollback``; o controle transacional pertence ao chamador.
    """
    cfg = config or carregar_configuracao_dados()

    titulo = (dados.titulo or "").strip()
    if len(titulo) < 3 or len(titulo) > 300:
        raise ErroValidacaoEntrada("Informe um título entre 3 e 300 caracteres.")

    orgao = (dados.orgao or "").strip() or "SEDUC-MT"
    if len(orgao) > 200:
        raise ErroValidacaoEntrada("Órgão deve ter no máximo 200 caracteres.")

    tipo = (dados.tipo or "").strip() or "Documento Oficial"
    if len(tipo) > 100:
        raise ErroValidacaoEntrada("Tipo do documento deve ter no máximo 100 caracteres.")

    url_origem = (dados.url_origem or "").strip() or None
    if url_origem and not url_origem.startswith(("http://", "https://")):
        raise ErroValidacaoEntrada("URL de origem deve começar com http:// ou https://.")

    codigo = normalizar_codigo_documento(dados.codigo_documento)
    servicos = list(normalizar_servicos(dados.servicos_relacionados))
    finalidade = (dados.finalidade or "").strip() or None
    observacoes = (dados.observacoes or "").strip() or None

    nome_seguro = Path((nome_arquivo or "documento.bin").replace("\\", "/")).name[:180]
    if not nome_seguro:
        nome_seguro = "documento.bin"

    validado = validar_entrada_multiformato(
        nome_seguro,
        conteudo,
        tipo_mime_informado=tipo_mime,
        config=cfg,
    )

    resultado_extracao = extrair_conteudo_multiformato(
        nome_seguro,
        conteudo,
        validado.formato_detectado,
        mascarar_pii_nos_elementos=True,
        preservar_institucional=True,
        config=cfg,
    )

    elementos_dict: list[dict[str, Any]] = []
    ordem_sequencial = 0
    for el in resultado_extracao.elementos:
        texto_limpo = (el.conteudo_texto or "").replace("\x00", "").strip()
        if not texto_limpo:
            continue
        ordem_sequencial += 1
        pagina_ok = el.pagina if (el.pagina is not None and el.pagina > 0) else None
        elementos_dict.append(
            {
                "ordem": ordem_sequencial,
                "tipo_elemento": el.tipo_elemento,
                "secao_hierarquia": el.secao_hierarquia,
                "pagina": pagina_ok,
                "linha_inicio": el.linha_inicio,
                "linha_fim": el.linha_fim,
                "conteudo_texto": texto_limpo,
                "dados_tabela_json": el.dados_tabela_json,
                "elemento_hash": el.elemento_hash,
                "metadados_origem": el.metadados_origem,
            }
        )

    if not elementos_dict:
        raise ErroValidacaoEntrada(
            "Não foi possível extrair conteúdo textual indexável do arquivo enviado."
        )

    chave_silo = f"acervo/{codigo}/{validado.sha256}/{nome_seguro}"
    armazenado = storage.enviar_se_ausente(
        cfg.bucket_bronze,
        chave_silo,
        conteudo,
        sha256_esperado=validado.sha256,
    )

    formato = validado.extensao.lstrip(".").lower() or validado.formato_detectado
    repo_cat = RepositorioCatalogo(sessao)
    repo_estrut = RepositorioAcervoEstruturado(sessao)

    fonte = repo_cat.upsert_fonte(
        codigo_documento=codigo,
        titulo=titulo,
        orgao=orgao,
        tipo=tipo,
        formato=formato,
        url_origem=url_origem,
        data_acesso=date.today(),
        status_vigencia="vigente",
        autorizado=True,
        servicos_relacionados=servicos,
        finalidade=finalidade,
        observacoes=observacoes,
    )

    versao_doc, criada_agora = repo_cat.registrar_versao_documento(
        fonte=fonte,
        sha256=validado.sha256,
        caminho_silo=armazenado.uri_s3,
        tamanho_bytes=len(conteudo),
        metodo_extracao=resultado_extracao.metodo_extracao,
        pii_detectado=resultado_extracao.pii_detectado,
        nao_confiavel=False,
    )
    if not criada_agora:
        versao_doc.vigente = True
        versao_doc.nao_confiavel = False
        sessao.flush()

    elementos_gravados = repo_estrut.salvar_elementos_idempotente(versao_doc, elementos_dict)
    sessao.flush()

    return ResultadoIngestaoAcervo(
        codigo_documento=fonte.codigo_documento,
        fonte_id=fonte.id,
        versao_documento_id=versao_doc.id,
        numero_versao=versao_doc.numero_versao,
        criada_agora=criada_agora,
        elementos_gravados=elementos_gravados,
        caminho_silo=armazenado.uri_s3,
        sha256=validado.sha256,
        formato=formato,
    )


def _ambiente_vetorial_pronto(sessao: Session) -> bool:
    bind = sessao.get_bind()
    if bind.dialect.name != "postgresql":
        return False
    insp = inspect(sessao.connection())
    return (
        insp.has_table("acervo_trechos", schema="public")
        and insp.has_table("acervo_embeddings", schema="public")
        and insp.has_table("modelos_embedding", schema="public")
        and insp.has_table("documentos_chunks_spans_trechos", schema="acervo_estruturado")
    )


def vetorizar_versao_acervo(
    sessao: Session,
    versao_documento_id: int,
    *,
    config: ConfiguracaoDados | None = None,
    provedor: ProvedorEmbeddings | None = None,
    worker_id: str = "portal-acervo",
    garantir_indice: bool = True,
) -> ResultadoVetorizacaoAcervo:
    """Executa o fluxo centralizado RF05 (chunking + projeção + embeddings) para a versão."""
    cfg = config or carregar_configuracao_dados()
    modelo_codigo = cfg.openai_embedding_model
    dimensoes = cfg.openai_embedding_dimensions

    if not _ambiente_vetorial_pronto(sessao):
        return ResultadoVetorizacaoAcervo(
            status="pendente",
            modelo_codigo=modelo_codigo,
            dimensoes=dimensoes,
            motivo="Ambiente vetorial PostgreSQL/pgvector (RF05) não disponível.",
        )

    cliente_criado: Any = None
    provedor_ativo = provedor
    if provedor_ativo is None:
        chave = (
            cfg.openai_api_key.get_secret_value().strip()
            if cfg.openai_api_key is not None
            else ""
        )
        if not chave:
            return ResultadoVetorizacaoAcervo(
                status="pendente",
                modelo_codigo=modelo_codigo,
                dimensoes=dimensoes,
                motivo="OPENAI_API_KEY não configurada para geração de embeddings.",
            )
        from openai import OpenAI

        cliente_criado = OpenAI(api_key=chave)
        provedor_ativo = ProvedorOpenAIEmbeddings(
            cliente=cliente_criado,
            lote_maximo=64,
            max_tentativas=4,
        )

    try:
        saida = indexar_versao(
            sessao,
            versao_documento_id,
            modelo_codigo=modelo_codigo,
            dimensoes=dimensoes,
            provedor=provedor_ativo,
            worker_id=worker_id,
        )
        indice_status = "nao_solicitado"
        if garantir_indice:
            try:
                with sessao.begin_nested():
                    RepositorioEmbeddings(sessao).garantir_indice_vetorial(
                        modelo_codigo=modelo_codigo
                    )
                indice_status = "garantido"
            except Exception as exc:
                indice_status = f"indisponivel: {exc}"

        resultados = saida.get("embeddings") or []
        inseridos = sum(1 for item in resultados if item.get("status") == "inserido")
        ja_persistidos = sum(1 for item in resultados if item.get("status") == "ja_persistido")
        return ResultadoVetorizacaoAcervo(
            status="indexado",
            modelo_codigo=modelo_codigo,
            dimensoes=dimensoes,
            chunks=int(saida.get("chunks", 0)),
            trechos=int(saida.get("trechos", 0)),
            embeddings_inseridos=inseridos,
            embeddings_ja_persistidos=ja_persistidos,
            indice_vetorial=indice_status,
        )
    except Exception as exc:
        return ResultadoVetorizacaoAcervo(
            status="pendente",
            modelo_codigo=modelo_codigo,
            dimensoes=dimensoes,
            motivo=str(exc),
        )
    finally:
        if cliente_criado is not None:
            cliente_criado.close()
