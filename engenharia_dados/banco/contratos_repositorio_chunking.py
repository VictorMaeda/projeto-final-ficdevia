"""Contratos do repositório transacional de chunks e proveniência do RF05.

Este módulo define somente a interface e os objetos de transporte da próxima
camada de persistência. Não executa SQL, não valida leases e não grava chunks,
spans ou estados de geração.

O chamador continua responsável por abrir a transação, executar ``commit`` ou
``rollback`` e garantir que a sessão não seja compartilhada entre workers. Uma
implementação concreta deverá realizar a validação de posse e a persistência
na mesma transação.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Protocol, runtime_checkable

from engenharia_dados.identidade.contratos_chunking import ChunkingResult

from .modelos_chunking import DocumentoChunk, DocumentoGeracaoChunking


class ErroPersistenciaChunking(RuntimeError):
    """Erro base para operações do repositório de persistência do RF05."""


class GeracaoChunkingNaoEncontrada(ErroPersistenciaChunking):
    """A geração lógica ou técnica solicitada não existe."""


class EstadoGeracaoChunkingInvalido(ErroPersistenciaChunking):
    """A operação não é compatível com o estado atual da geração."""


class PosseChunkingInvalida(ErroPersistenciaChunking):
    """Worker, token ou lease não correspondem à posse atual."""


class VersaoDocumentoIncompativel(ErroPersistenciaChunking):
    """A geração, o resultado ou a proveniência apontam para versões diferentes."""


class ConflitoIdempotenciaChunking(ErroPersistenciaChunking):
    """Já existe resultado diferente para a mesma geração e composição."""


class IntegridadeChunkingInvalida(ErroPersistenciaChunking):
    """Resultado, spans ou contagens não atendem aos contratos persistidos."""


def _id_positivo(valor: int, nome: str) -> None:
    if isinstance(valor, bool) or not isinstance(valor, int) or valor < 1:
        raise ValueError(f"{nome} deve ser inteiro positivo")


@dataclass(frozen=True)
class PosseChunking:
    """Identificação da posse exigida para uma operação transacional futura."""

    geracao_id: int
    worker_id: str
    fencing_token: int

    def __post_init__(self) -> None:
        _id_positivo(self.geracao_id, "geracao_id")
        _id_positivo(self.fencing_token, "fencing_token")
        if not isinstance(self.worker_id, str) or not self.worker_id.strip():
            raise ValueError("worker_id deve ser texto não vazio")


@dataclass(frozen=True)
class EntradaPersistenciaChunking:
    """Resultado de chunking acompanhado do vínculo documental e da posse."""

    posse: PosseChunking
    versao_documento_id: int
    resultado: ChunkingResult

    def __post_init__(self) -> None:
        if not isinstance(self.posse, PosseChunking):
            raise TypeError("posse deve ser PosseChunking")
        _id_positivo(self.versao_documento_id, "versao_documento_id")
        if not isinstance(self.resultado, ChunkingResult):
            raise TypeError("resultado deve ser ChunkingResult")


@dataclass(frozen=True)
class ResultadoPersistenciaChunking:
    """Resumo observável de uma persistência confirmada pelo repositório."""

    geracao_id: int
    generation_id: str
    versao_documento_id: int
    chunks_persistidos: int
    spans_persistidos: int
    resultado_idempotente: bool = False

    def __post_init__(self) -> None:
        _id_positivo(self.geracao_id, "geracao_id")
        _id_positivo(self.versao_documento_id, "versao_documento_id")
        if not isinstance(self.generation_id, str) or not self.generation_id.strip():
            raise ValueError("generation_id deve ser texto não vazio")
        for nome, valor in (
            ("chunks_persistidos", self.chunks_persistidos),
            ("spans_persistidos", self.spans_persistidos),
        ):
            if isinstance(valor, bool) or not isinstance(valor, int) or valor < 0:
                raise ValueError(f"{nome} deve ser inteiro não negativo")
        if not isinstance(self.resultado_idempotente, bool):
            raise TypeError("resultado_idempotente deve ser booleano")


@runtime_checkable
class RepositorioPersistenciaChunking(Protocol):
    """Interface transacional para gerações, chunks e spans do RF05.

    Os métodos são contratos, não implementações. Uma implementação deve:

    * bloquear e atualizar a geração antes de validar worker, token e lease;
    * persistir chunks e spans dentro da mesma transação da conclusão;
    * deixar ``commit`` e ``rollback`` sob responsabilidade do chamador;
    * nunca substituir uma geração concluída nem publicar elegibilidade
      documental permanente;
    * não assumir responsabilidades de embeddings ou recuperação vetorial.
    """

    def validar_posse(self, posse: PosseChunking) -> DocumentoGeracaoChunking:
        """Retorna a geração atualizada sob lock ou lança erro de posse."""
        ...

    def persistir_resultado(
        self, entrada: EntradaPersistenciaChunking
    ) -> ResultadoPersistenciaChunking:
        """Persiste chunks e spans, sem confirmar a transação do chamador."""
        ...

    def concluir_geracao(
        self,
        posse: PosseChunking,
        *,
        quantidade_chunks: int,
        quantidade_spans: int,
    ) -> DocumentoGeracaoChunking:
        """Conclui atomicamente a geração após a persistência validada."""
        ...

    def obter_geracao(self, generation_id: str) -> DocumentoGeracaoChunking | None:
        """Obtém uma geração pelo identificador lógico, sem alterar seu estado."""
        ...

    def listar_chunks_concluidos(
        self, versao_documento_id: int
    ) -> Sequence[DocumentoChunk]:
        """Lista chunks somente de gerações tecnicamente concluídas."""
        ...
