"""Persistência transacional de embeddings associados a trechos físicos."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from sqlalchemy import bindparam, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .contratos_embeddings import EmbeddingTrecho, SolicitacaoEmbeddingTrecho


class ErroPersistenciaEmbedding(RuntimeError):
    """Falha explícita ao validar ou persistir um embedding."""


class TrechoEmbeddingNaoEncontrado(ErroPersistenciaEmbedding):
    """O trecho físico não existe."""


class ModeloEmbeddingNaoEncontrado(ErroPersistenciaEmbedding):
    """O modelo ou sua dimensão não estão registrados."""


class HashEmbeddingIncompativel(ErroPersistenciaEmbedding):
    """O conteúdo do trecho mudou ou o hash informado é ausente."""


class EmbeddingLegadoNaoVerificado(ErroPersistenciaEmbedding):
    """Já existe vetor sem hash histórico verificável."""


class EmbeddingConflitante(ErroPersistenciaEmbedding):
    """Já existe vetor com identidade de conteúdo incompatível."""


@dataclass(frozen=True)
class ProvenienciaTrecho:
    """Uma associação física, sem escolher entre múltiplos chunks."""

    trecho_id: int
    span_id: int
    chunk_pk: int
    chunk_id: str
    geracao_id: int
    versao_documento_id: int


@dataclass(frozen=True)
class ResultadoPersistenciaEmbedding:
    trecho_id: int
    status: Literal["inserido", "ja_persistido"]


@dataclass(frozen=True)
class ResultadoPersistenciaEmbeddings:
    resultados: tuple[ResultadoPersistenciaEmbedding, ...]

    @property
    def inseridos(self) -> tuple[int, ...]:
        return tuple(item.trecho_id for item in self.resultados if item.status == "inserido")

    @property
    def ja_persistidos(self) -> tuple[int, ...]:
        return tuple(item.trecho_id for item in self.resultados if item.status == "ja_persistido")


_TRECHO = text("SELECT sha256 FROM public.acervo_trechos WHERE id = :trecho_id")
_MODELO = text("SELECT dimensoes FROM public.modelos_embedding WHERE codigo = :modelo_codigo")
_INSERIR_MODELO = text(
    """
    INSERT INTO public.modelos_embedding (codigo, dimensoes, descricao)
    VALUES (:modelo_codigo, :dimensoes, :descricao)
    ON CONFLICT (codigo) DO NOTHING
    """
)
_EMBEDDING = text(
    """
    SELECT dimensoes, conteudo_sha256
    FROM public.acervo_embeddings
    WHERE trecho_id = :trecho_id AND modelo_codigo = :modelo_codigo
    """
)
_EMBEDDINGS_LOTE = text(
    """
    SELECT trecho_id, dimensoes, conteudo_sha256
    FROM public.acervo_embeddings
    WHERE modelo_codigo = :modelo_codigo
      AND trecho_id IN :trecho_ids
    """
).bindparams(bindparam("trecho_ids", expanding=True))
_INSERIR = text(
    """
    INSERT INTO public.acervo_embeddings
        (trecho_id, modelo_codigo, dimensoes, embedding, conteudo_sha256)
    VALUES (:trecho_id, :modelo_codigo, :dimensoes,
            CAST(:embedding AS public.vector), :conteudo_sha256)
    """
)
_PROVENIENCIA = text(
    """
    SELECT a.trecho_id, s.id AS span_id, c.id AS chunk_pk, c.chunk_id,
           c.geracao_id, s.versao_documento_id
    FROM acervo_estruturado.documentos_chunks_spans_trechos a
    JOIN acervo_estruturado.documentos_chunks_spans s
      ON s.id = a.documento_chunk_span_id
    JOIN acervo_estruturado.documentos_chunks c
      ON c.id = s.documento_chunk_id
    WHERE a.trecho_id = :trecho_id
    ORDER BY s.id
    """
)


def _vetor_sql(vetor: tuple[float, ...]) -> str:
    return "[" + ",".join(repr(float(valor)) for valor in vetor) + "]"


class RepositorioEmbeddings:
    """Persiste embeddings sem controlar a transação do chamador."""

    def __init__(self, sessao: Session) -> None:
        if not isinstance(sessao, Session):
            raise TypeError("sessao deve ser Session")
        self.sessao = sessao

    def consultar_proveniencia(self, trecho_id: int) -> tuple[ProvenienciaTrecho, ...]:
        """Retorna todas as associações do trecho, sem escolher um chunk."""
        linhas = self.sessao.execute(_PROVENIENCIA, {"trecho_id": trecho_id}).mappings()
        return tuple(ProvenienciaTrecho(**dict(linha)) for linha in linhas)

    def garantir_modelo(
        self,
        *,
        modelo_codigo: str,
        dimensoes: int,
        descricao: str | None = None,
    ) -> None:
        """Garante que o modelo e sua dimensão estejam registrados em ``public.modelos_embedding``."""
        if not isinstance(modelo_codigo, str) or not modelo_codigo.strip():
            raise ValueError("modelo_codigo deve ser texto não vazio")
        if isinstance(dimensoes, bool) or not isinstance(dimensoes, int) or dimensoes <= 0:
            raise ValueError("dimensoes deve ser inteiro positivo")
        with self.sessao.no_autoflush:
            dim_existente = self.sessao.scalar(_MODELO, {"modelo_codigo": modelo_codigo})
            if dim_existente is not None:
                if int(dim_existente) != dimensoes:
                    raise ModeloEmbeddingNaoEncontrado(
                        f"modelo ou dimensão incompatível: {modelo_codigo}"
                    )
                return
            self.sessao.execute(
                _INSERIR_MODELO,
                {
                    "modelo_codigo": modelo_codigo,
                    "dimensoes": dimensoes,
                    "descricao": descricao
                    or f"Modelo {modelo_codigo} ({dimensoes} dimensões)",
                },
            )

    def garantir_indice_vetorial(self, *, modelo_codigo: str) -> None:
        """Aciona a procedure oficial ``public.criar_indice_embedding`` para o modelo."""
        if not isinstance(modelo_codigo, str) or not modelo_codigo.strip():
            raise ValueError("modelo_codigo deve ser texto não vazio")
        self.sessao.execute(
            text("CALL public.criar_indice_embedding(:modelo_codigo)"),
            {"modelo_codigo": modelo_codigo},
        )

    def filtrar_pendentes(
        self,
        solicitacoes: tuple[SolicitacaoEmbeddingTrecho, ...],
        *,
        modelo_codigo: str,
        dimensoes: int,
    ) -> tuple[SolicitacaoEmbeddingTrecho, ...]:
        """Filtra apenas trechos sem embedding válido para ``modelo_codigo`` e ``sha256``."""
        if not isinstance(solicitacoes, tuple):
            raise TypeError("solicitacoes deve ser uma tupla")
        if not solicitacoes:
            return ()
        if any(not isinstance(item, SolicitacaoEmbeddingTrecho) for item in solicitacoes):
            raise TypeError("solicitacoes deve conter SolicitacaoEmbeddingTrecho")
        ids = [item.trecho_id for item in solicitacoes]
        if len(set(ids)) != len(ids):
            raise ErroPersistenciaEmbedding("trecho_id duplicado no lote")

        with self.sessao.no_autoflush:
            existentes_rows = self.sessao.execute(
                _EMBEDDINGS_LOTE,
                {"modelo_codigo": modelo_codigo, "trecho_ids": ids},
            ).mappings()
            existentes = {int(row["trecho_id"]): row for row in existentes_rows}

        pendentes: list[SolicitacaoEmbeddingTrecho] = []
        for item in solicitacoes:
            existente = existentes.get(item.trecho_id)
            if existente is None:
                pendentes.append(item)
                continue
            hash_existente = existente["conteudo_sha256"]
            if hash_existente is None:
                raise EmbeddingLegadoNaoVerificado(
                    f"embedding legado não verificado para trecho {item.trecho_id}"
                )
            if item.sha256 is None:
                raise HashEmbeddingIncompativel(f"hash ausente para trecho {item.trecho_id}")
            if str(hash_existente).lower() != item.sha256.lower():
                raise EmbeddingConflitante(f"embedding incompatível para trecho {item.trecho_id}")
            if int(existente["dimensoes"]) != dimensoes:
                raise ModeloEmbeddingNaoEncontrado(
                    f"dimensão incompatível para trecho {item.trecho_id}"
                )
        return tuple(pendentes)

    def persistir(
        self, embeddings: tuple[EmbeddingTrecho, ...]
    ) -> ResultadoPersistenciaEmbeddings:
        if not isinstance(embeddings, tuple) or not embeddings:
            raise TypeError("embeddings deve ser uma tupla não vazia")
        if any(not isinstance(item, EmbeddingTrecho) for item in embeddings):
            raise TypeError("embeddings deve conter EmbeddingTrecho")
        ids = [item.trecho_id for item in embeddings]
        if len(set(ids)) != len(ids):
            raise ErroPersistenciaEmbedding("trecho_id duplicado no lote")

        validados: list[EmbeddingTrecho] = []
        existentes: dict[int, bool] = {}
        with self.sessao.no_autoflush:
            for item in embeddings:
                if item.sha256 is None:
                    raise HashEmbeddingIncompativel(f"hash ausente para trecho {item.trecho_id}")
                trecho_hash = self.sessao.scalar(_TRECHO, {"trecho_id": item.trecho_id})
                if trecho_hash is None:
                    raise TrechoEmbeddingNaoEncontrado(f"trecho {item.trecho_id} não encontrado")
                if str(trecho_hash).lower() != item.sha256.lower():
                    raise HashEmbeddingIncompativel(f"hash incompatível para trecho {item.trecho_id}")
                dimensoes_modelo = self.sessao.scalar(_MODELO, {"modelo_codigo": item.modelo_codigo})
                if dimensoes_modelo is None or int(dimensoes_modelo) != item.dimensoes:
                    raise ModeloEmbeddingNaoEncontrado(f"modelo ou dimensão incompatível: {item.modelo_codigo}")
                existente = self.sessao.execute(
                    _EMBEDDING,
                    {"trecho_id": item.trecho_id, "modelo_codigo": item.modelo_codigo},
                ).mappings().one_or_none()
                if existente is None:
                    validados.append(item)
                    continue
                hash_existente = existente["conteudo_sha256"]
                if hash_existente is None:
                    raise EmbeddingLegadoNaoVerificado(
                        f"embedding legado não verificado para trecho {item.trecho_id}"
                    )
                if str(hash_existente).lower() != item.sha256.lower():
                    raise EmbeddingConflitante(f"embedding incompatível para trecho {item.trecho_id}")
                if int(existente["dimensoes"]) != item.dimensoes:
                    raise ModeloEmbeddingNaoEncontrado(f"dimensão incompatível para trecho {item.trecho_id}")
                existentes[item.trecho_id] = True

            status_por_id: dict[int, Literal["inserido", "ja_persistido"]] = {
                trecho_id: "ja_persistido" for trecho_id in ids if existentes.get(trecho_id)
            }
            for item in validados:
                try:
                    self.sessao.execute(
                        _INSERIR,
                        {
                            "trecho_id": item.trecho_id,
                            "modelo_codigo": item.modelo_codigo,
                            "dimensoes": item.dimensoes,
                            "embedding": _vetor_sql(item.vetor),
                            "conteudo_sha256": item.sha256.lower(),
                        },
                    )
                except IntegrityError as exc:
                    raise EmbeddingConflitante(f"conflito ao persistir trecho {item.trecho_id}") from exc
                status_por_id[item.trecho_id] = "inserido"
        return ResultadoPersistenciaEmbeddings(
            tuple(ResultadoPersistenciaEmbedding(trecho_id, status_por_id[trecho_id]) for trecho_id in ids)
        )
