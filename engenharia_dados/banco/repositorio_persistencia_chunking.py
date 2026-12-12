"""Validação de entrada para a persistência de chunking do RF05.

Esta primeira implementação é deliberadamente somente leitura. Ela valida a
coerência entre a entrada do pipeline e os registros documentais e de geração,
mas ainda não grava chunks, spans ou estados de processamento.

``ChunkSourceSpan.localizacao`` é representado pelo contrato canônico como uma
sequência ordenada de pares. O modelo persistido atualmente aceita um objeto
JSON. A conversão para persistência fica pendente de decisão explícita; este
módulo não converte nem descarta essa informação silenciosamente.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from engenharia_dados.identidade.chunking import representar_span_para_proveniencia
from engenharia_dados.identidade.contratos_chunking import (
    ChunkingResult,
    EstadoChunking,
    PapelSpan,
    _exigir_hash,
)
from engenharia_dados.identidade.serializacao_canonica import sha256_canonical

from .contratos_repositorio_chunking import (
    EntradaPersistenciaChunking,
    IntegridadeChunkingInvalida,
    RepositorioPersistenciaChunking,
    ResultadoPersistenciaChunking,
    VersaoDocumentoIncompativel,
)
from .modelos_chunking import (
    DocumentoChunk,
    DocumentoGeracaoChunking,
)
from .modelos_dados import DocumentoElemento, DocumentoVersao, FonteAcervo


class RepositorioPersistenciaChunkingSQLAlchemy(RepositorioPersistenciaChunking):
    """Valida entradas antes da futura persistência transacional.

    Os métodos desta etapa não executam escritas, ``flush``, ``commit`` ou
    ``rollback``. A sessão é consultada sob ``no_autoflush`` para que a
    validação não persista alterações pendentes incidentalmente.
    """

    def __init__(self, sessao: Session) -> None:
        self.sessao = sessao

    def validar_entrada(self, entrada: EntradaPersistenciaChunking) -> None:
        """Valida a entrada e os vínculos documentais sem alterar o banco."""
        if not isinstance(entrada, EntradaPersistenciaChunking):
            raise TypeError("entrada deve ser EntradaPersistenciaChunking")

        posse = entrada.posse
        resultado = entrada.resultado
        if resultado.estado is not EstadoChunking.CONCLUIDA:
            raise IntegridadeChunkingInvalida(
                "o resultado deve estar concluído para persistência"
            )
        if resultado.erros:
            raise IntegridadeChunkingInvalida(
                "resultado concluído não pode conter erros"
            )
        if resultado.input_hash is None:
            raise IntegridadeChunkingInvalida(
                "input_hash é obrigatório para validar a entrada"
            )

        with self.sessao.no_autoflush:
            versao = self.sessao.get(DocumentoVersao, entrada.versao_documento_id)
            geracao = self.sessao.get(DocumentoGeracaoChunking, posse.geracao_id)
            fonte = None if versao is None else self.sessao.get(FonteAcervo, versao.fonte_id)

        if versao is None or fonte is None:
            raise VersaoDocumentoIncompativel(
                "versão documental ou fonte de origem não encontrada"
            )
        if geracao is None:
            raise IntegridadeChunkingInvalida("geração técnica não encontrada")
        if geracao.versao_documento_id != versao.id:
            raise VersaoDocumentoIncompativel(
                "geração e entrada apontam para versões documentais diferentes"
            )
        if geracao.generation_id != posse.generation_id:
            raise IntegridadeChunkingInvalida(
                "generation_id da posse não corresponde à geração persistida"
            )
        if resultado.generation_id != posse.generation_id:
            raise IntegridadeChunkingInvalida(
                "generation_id do resultado não corresponde à posse"
            )
        if geracao.input_hash != resultado.input_hash:
            raise IntegridadeChunkingInvalida(
                "input_hash do resultado não corresponde à geração"
            )

        config = resultado.config
        config_canonica = config.representacao_canonica()
        config_hash = config.config_hash
        _exigir_hash(config_hash, "config_hash")
        if sha256_canonical(config_canonica) != config_hash:
            raise IntegridadeChunkingInvalida(
                "configuração canônica não corresponde ao config_hash"
            )
        if geracao.config_hash != config_hash:
            raise IntegridadeChunkingInvalida(
                "config_hash do resultado não corresponde à geração"
            )
        if geracao.config_canonica != config_canonica:
            raise IntegridadeChunkingInvalida(
                "configuração canônica do resultado diverge da geração"
            )

        self._validar_drafts(resultado, entrada.versao_documento_id)

    def _validar_drafts(self, resultado: ChunkingResult, versao_id: int) -> None:
        ids: set[str] = set()
        elemento_ids = {
            span.elemento_id
            for draft in resultado.drafts
            for span in draft.spans
        }
        with self.sessao.no_autoflush:
            existentes = set(
                self.sessao.scalars(
                    select(DocumentoElemento.id).where(
                        DocumentoElemento.versao_documento_id == versao_id,
                        DocumentoElemento.id.in_(elemento_ids),
                    )
                ).all()
            ) if elemento_ids else set()

        ausentes = elemento_ids - existentes
        if ausentes:
            raise VersaoDocumentoIncompativel(
                f"elementos não pertencem à versão documental: {sorted(ausentes)}"
            )

        for ordem, draft in enumerate(resultado.drafts):
            if draft.chunk_id in ids:
                raise IntegridadeChunkingInvalida(
                    f"chunk_id duplicado no resultado: {draft.chunk_id}"
                )
            ids.add(draft.chunk_id)
            if not draft.spans:
                raise IntegridadeChunkingInvalida(
                    f"chunk na ordem {ordem} não possui spans"
                )
            for span in draft.spans:
                self._validar_span(span, versao_id)

    @staticmethod
    def _validar_span(span: Any, versao_id: int) -> None:
        proveniencia = representar_span_para_proveniencia(span)
        if proveniencia["papel"] not in {PapelSpan.CONTEUDO.value, PapelSpan.CONTEXTO.value}:
            raise IntegridadeChunkingInvalida("papel de span inválido")
        if span.elemento_id < 1:
            raise IntegridadeChunkingInvalida("elemento_id de span inválido")
        if span.offsets_mapeados and any(
            proveniencia[nome] is None
            for nome in (
                "offset_original_inicio",
                "offset_original_fim",
                "offset_normalizado_inicio",
                "offset_normalizado_fim",
            )
        ):
            raise IntegridadeChunkingInvalida(
                "offsets_mapeados exige intervalos completos"
            )
        if versao_id < 1:
            raise VersaoDocumentoIncompativel("versão documental inválida")

    def validar_posse(self, posse: Any) -> Any:
        raise NotImplementedError("validação operacional de posse será implementada depois")

    def persistir_e_concluir(
        self, entrada: EntradaPersistenciaChunking
    ) -> ResultadoPersistenciaChunking:
        self.validar_entrada(entrada)
        raise NotImplementedError(
            "persistência de chunks, spans e conclusão será implementada depois"
        )

    def obter_geracao(self, generation_id: str) -> DocumentoGeracaoChunking | None:
        raise NotImplementedError("consulta de gerações será implementada depois")

    def listar_chunks_concluidos(self, versao_documento_id: int) -> Sequence[DocumentoChunk]:
        raise NotImplementedError("consulta de chunks concluídos será implementada depois")
