"""Orquestração mínima local do RF05 para indexação e consulta textual."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import fields, is_dataclass
from datetime import date, datetime
from enum import Enum
from typing import Any

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from engenharia_dados.banco.adaptador_elementos import construir_elementos_chunking
from engenharia_dados.banco.contratos_repositorio_chunking import (
    EntradaPersistenciaChunking,
    PosseChunking,
)
from engenharia_dados.banco.modelos_chunking import (
    DocumentoChunk,
)
from engenharia_dados.banco.modelos_dados import DocumentoElemento, DocumentoVersao
from engenharia_dados.banco.projecao_trechos_chunking import projetar_spans_em_trechos
from engenharia_dados.banco.repositorio_chunking import LeaseRepository
from engenharia_dados.banco.repositorio_persistencia_chunking import (
    RepositorioPersistenciaChunkingSQLAlchemy,
)
from engenharia_dados.configuracao_dados import carregar_configuracao_dados
from engenharia_dados.identidade.chunking import chunk_documento
from engenharia_dados.identidade.contratos_chunking import (
    ChunkingConfig,
    ChunkingInput,
    UnidadeChunk,
)

from .contratos_embeddings import ProvedorEmbeddings, SolicitacaoEmbeddingTrecho
from .executor_postgres import ExecutorRecuperacaoPostgreSQL
from .ponte_consulta_textual import PonteConsultaTextual
from .provedor_embeddings import ProvedorOpenAIEmbeddings
from .repositorio_embeddings import RepositorioEmbeddings
from .servico_embeddings import gerar_embeddings_trechos


def criar_provedor_openai(
    *,
    lote_maximo: int = 64,
    max_tentativas: int = 1,
    espera_base_segundos: float = 2.0,
) -> ProvedorOpenAIEmbeddings:
    """Cria o provider usando ``OPENAI_API_KEY`` do ambiente ou do ``.env`` local."""
    chave_configurada = carregar_configuracao_dados().openai_api_key
    if chave_configurada is None:
        raise RuntimeError("OPENAI_API_KEY não configurada no processo")
    chave = chave_configurada.get_secret_value()
    try:
        from openai import OpenAI
    except ImportError as exc:
        raise RuntimeError("dependência OpenAI não instalada; use o extra extracao") from exc
    return ProvedorOpenAIEmbeddings(
        cliente=OpenAI(api_key=chave),
        lote_maximo=lote_maximo,
        max_tentativas=max_tentativas,
        espera_base_segundos=espera_base_segundos,
    )


def validar_banco_postgres(sessao: Session, nome_esperado: str) -> None:
    """Impede execução em SQLite ou em um banco diferente do explicitamente informado."""
    bind = sessao.get_bind()
    if bind.dialect.name != "postgresql":
        raise RuntimeError("o pipeline RF05 exige PostgreSQL com pgvector")
    atual = sessao.scalar(text("SELECT current_database()"))
    if atual != nome_esperado:
        raise RuntimeError("o banco conectado não corresponde ao nome esperado")


def _carregar_chunks(sessao: Session, geracao_id: int) -> tuple[DocumentoChunk, ...]:
    return tuple(
        sessao.scalars(
            select(DocumentoChunk)
            .where(DocumentoChunk.geracao_id == geracao_id)
            .order_by(DocumentoChunk.ordem_apresentacao, DocumentoChunk.id)
        ).all()
    )


def indexar_versao(
    sessao: Session,
    versao_documento_id: int,
    *,
    modelo_codigo: str,
    dimensoes: int,
    provedor: ProvedorEmbeddings,
    worker_id: str = "rf05-cli",
) -> dict[str, Any]:
    """Executa chunking, projeção e embeddings para uma versão já ingerida.

    A ingestão da fonte e dos elementos ocorre antes, pelos componentes de acervo.
    Esta função deixa commit e rollback sob responsabilidade do chamador.
    """
    versao = sessao.get(DocumentoVersao, versao_documento_id)
    if versao is None:
        raise ValueError("versão documental não encontrada")
    config_chunking = ChunkingConfig(
        unidade=UnidadeChunk.CARACTERES,
        tamanho_minimo=200,
        tamanho_alvo=1200,
        tamanho_maximo=2400,
        sobreposicao=200,
        allow_hard_split=True,
    )
    elementos = construir_elementos_chunking(
        sessao,
        versao_documento_id,
        config=config_chunking,
        desambiguar_ocorrencias=True,
    )
    entrada = ChunkingInput(
        versao_documento_id=versao_documento_id,
        documento_sha256=versao.sha256,
        config=config_chunking,
        elementos=elementos,
    )
    resultado = chunk_documento(entrada)
    repositorio = RepositorioPersistenciaChunkingSQLAlchemy(sessao)
    geracao = repositorio.criar_ou_obter_geracao(
        entrada,
        estrategia_versao=entrada.config.estrategia_versao,
        versao_algoritmo=entrada.config.versao_algoritmo,
        versao_serializacao="canonical-json-v1",
        contrato_identidade="chunk-id-v3",
    )

    if geracao.estado == "pendente":
        tentativa = LeaseRepository(sessao).adquirir(geracao.id, worker_id=worker_id)
        posse = PosseChunking(
            geracao_id=geracao.id,
            generation_id=geracao.generation_id,
            worker_id=worker_id,
            fencing_token=tentativa.fencing_token,
            numero_tentativa=tentativa.numero,
        )
        repositorio.persistir_e_concluir(
            EntradaPersistenciaChunking(
                posse=posse,
                versao_documento_id=versao_documento_id,
                resultado=resultado,
            )
        )
    elif geracao.estado != "concluida":
        raise RuntimeError(f"geração existente em estado incompatível: {geracao.estado}")

    chunks = _carregar_chunks(sessao, geracao.id)
    elementos_por_id = {item.elemento_id: item.conteudo_normalizado for item in elementos}
    registros = sessao.scalars(
        select(DocumentoElemento).where(DocumentoElemento.versao_documento_id == versao_documento_id)
    ).all()
    versoes = {item.id: item.versao_documento_id for item in registros}
    paginas = {
        item.id: (item.pagina if item.pagina is not None and item.pagina > 0 else None)
        for item in registros
    }
    referencias = {item.id: f"{versao.fonte.codigo_documento}#elemento-{item.id}" for item in registros}
    projetar_spans_em_trechos(
        sessao,
        chunks,
        elementos_por_id,
        versoes_elementos=versoes,
        versao_segmentacao="rf05-v1",
        referencias_origem=referencias,
        paginas=paginas,
    )
    sessao.flush()
    solicitacoes_lista: list[SolicitacaoEmbeddingTrecho] = []
    ids_trechos_vistos: set[int] = set()
    for chunk in chunks:
        for span in chunk.spans:
            for associacao in span.trechos_acervo:
                trecho = associacao.trecho
                if trecho.id in ids_trechos_vistos:
                    continue
                ids_trechos_vistos.add(trecho.id)
                solicitacoes_lista.append(
                    SolicitacaoEmbeddingTrecho(
                        trecho_id=trecho.id,
                        conteudo=trecho.conteudo,
                        sha256=trecho.sha256,
                        versao_segmentacao=trecho.versao_segmentacao,
                    )
                )
    solicitacoes = tuple(solicitacoes_lista)
    if not solicitacoes:
        raise RuntimeError("a versão não produziu trechos físicos indexáveis")
    repo_embeddings = RepositorioEmbeddings(sessao)
    repo_embeddings.garantir_modelo(modelo_codigo=modelo_codigo, dimensoes=dimensoes)
    pendentes = repo_embeddings.filtrar_pendentes(
        solicitacoes,
        modelo_codigo=modelo_codigo,
        dimensoes=dimensoes,
    )
    status_por_id: dict[int, str] = {}
    if pendentes:
        embeddings = gerar_embeddings_trechos(
            pendentes,
            provedor,
            modelo_codigo=modelo_codigo,
            dimensoes=dimensoes,
        )
        persistidos = repo_embeddings.persistir(embeddings)
        status_por_id = {item.trecho_id: item.status for item in persistidos.resultados}
    resultados_embeddings = [
        {
            "trecho_id": item.trecho_id,
            "status": status_por_id.get(item.trecho_id, "ja_persistido"),
        }
        for item in solicitacoes
    ]
    return {
        "versao_documento_id": versao_documento_id,
        "generation_id": geracao.generation_id,
        "chunks": len(chunks),
        "trechos": len(solicitacoes),
        "embeddings": resultados_embeddings,
    }


def indexar_acervo_pendente(
    sessao: Session,
    *,
    modelo_codigo: str,
    dimensoes: int,
    provedor: ProvedorEmbeddings,
    worker_id: str = "rf05-lote",
    versoes_ids: Sequence[int] | None = None,
    garantir_indice: bool = True,
) -> dict[str, Any]:
    """Indexa em lote todas as versões vigentes e autorizadas elegíveis para RAG."""
    repo_embeddings = RepositorioEmbeddings(sessao)
    repo_embeddings.garantir_modelo(modelo_codigo=modelo_codigo, dimensoes=dimensoes)

    if versoes_ids is not None:
        ids_alvo = [int(v) for v in versoes_ids]
    else:
        ids_alvo = [
            int(row)
            for row in sessao.scalars(
                text(
                    """
                    SELECT v.id
                    FROM acervo_estruturado.documentos_versoes v
                    JOIN catalogo_local.fontes_acervo f ON f.id = v.fonte_id
                    WHERE f.autorizado = true
                      AND v.vigente = true
                      AND (f.vigencia_inicio IS NULL OR f.vigencia_inicio <= CURRENT_DATE)
                      AND (f.vigencia_fim IS NULL OR f.vigencia_fim >= CURRENT_DATE)
                      AND EXISTS (
                          SELECT 1
                          FROM acervo_estruturado.documentos_elementos e
                          WHERE e.versao_documento_id = v.id
                      )
                    ORDER BY v.id
                    """
                )
            ).all()
        ]

    indexadas: list[dict[str, Any]] = []
    ignoradas: list[dict[str, Any]] = []
    erros: list[dict[str, Any]] = []

    for versao_id in ids_alvo:
        try:
            with sessao.begin_nested():
                res = indexar_versao(
                    sessao,
                    versao_id,
                    modelo_codigo=modelo_codigo,
                    dimensoes=dimensoes,
                    provedor=provedor,
                    worker_id=worker_id,
                )
            indexadas.append(res)
        except RuntimeError as exc:
            if "não produziu trechos físicos indexáveis" in str(exc):
                ignoradas.append({"versao_documento_id": versao_id, "motivo": str(exc)})
            else:
                erros.append({"versao_documento_id": versao_id, "erro": str(exc)})
        except Exception as exc:
            erros.append({"versao_documento_id": versao_id, "erro": str(exc)})

    indice_vetorial = "nao_solicitado"
    if garantir_indice:
        try:
            with sessao.begin_nested():
                repo_embeddings.garantir_indice_vetorial(modelo_codigo=modelo_codigo)
            indice_vetorial = "garantido"
        except Exception as exc:
            indice_vetorial = f"indisponivel: {exc}"

    return {
        "modelo_codigo": modelo_codigo,
        "dimensoes": dimensoes,
        "versoes_encontradas": len(ids_alvo),
        "indexadas": indexadas,
        "ignoradas": ignoradas,
        "erros": erros,
        "indice_vetorial": indice_vetorial,
    }


def consultar_acervo(
    sessao: Session,
    pergunta: str,
    *,
    modelo_codigo: str,
    dimensoes: int,
    limite: int,
    provedor: ProvedorEmbeddings,
) -> Any:
    """Executa consulta textual somente leitura e retorna o resultado RF05."""
    executor = ExecutorRecuperacaoPostgreSQL(sessao)
    ponte = PonteConsultaTextual(
        provedor,
        executor,
        modelo_codigo=modelo_codigo,
        dimensoes=dimensoes,
    )
    return ponte.executar(pergunta, limite=limite)


def _serializar(valor: Any) -> Any:
    """Converte os DTOs imutáveis do RF05 em JSON sem expor objetos internos."""
    if isinstance(valor, Enum):
        return valor.value
    if is_dataclass(valor) and not isinstance(valor, type):
        return {campo.name: _serializar(getattr(valor, campo.name)) for campo in fields(valor)}
    if isinstance(valor, dict):
        return {str(chave): _serializar(item) for chave, item in valor.items()}
    if isinstance(valor, (tuple, list)):
        return [_serializar(item) for item in valor]
    if isinstance(valor, (datetime, date)):
        return valor.isoformat()
    return valor


def resultado_para_json(resultado: Any) -> dict[str, Any]:
    """Serializa um ``ResultadoRecuperacao`` preservando estados e candidatas."""
    serializado = _serializar(resultado)
    if not isinstance(serializado, dict):
        raise TypeError("resultado de recuperacao invalido")
    return serializado
