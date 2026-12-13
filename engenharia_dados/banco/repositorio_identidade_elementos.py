"""Criação e reutilização idempotente das identidades históricas de elementos."""

from __future__ import annotations

import re
from typing import Any

from sqlalchemy import JSON, inspect, select
from sqlalchemy.orm import Session
from sqlalchemy.orm.attributes import NO_VALUE

from engenharia_dados.identidade.contratos_chunking import ChunkingConfig, ElementoChunkInput
from engenharia_dados.identidade.elementos import (
    ELEMENT_ANCHOR_VERSION,
    ELEMENT_FINGERPRINT_VERSION,
    LEGACY_ELEMENT_ANCHOR_VERSION,
    calcular_element_anchor_v1,
    calcular_element_content_hash,
    calcular_element_fingerprint,
    representar_descritor_canonico,
)
from engenharia_dados.identidade.normalizacao import NORMALIZACAO_ELEMENTO_VERSION
from engenharia_dados.identidade.serializacao_canonica import canonical_json_bytes

from .adaptador_elementos import construir_elemento_chunk_input
from .modelos_dados import DocumentoElemento, DocumentoVersao
from .modelos_identidade_elementos import DocumentoElementoIdentidade


class ConflitoIdentidadeElemento(ValueError):
    """A mesma chave contratual já possui snapshots ou hashes divergentes."""


class ElementoIdentidadeInvalido(ValueError):
    """A entrada não corresponde ao elemento documental persistido."""


def _verificar_json_carregado(sessao: Session, obj: Any) -> None:
    """Rejeita divergencia ambigua de JSON antes do refresh."""
    estado = inspect(obj)
    if not estado.persistent or estado.identity is None:
        return
    colunas = [
        propriedade.columns[0]
        for propriedade in estado.mapper.column_attrs
        if isinstance(propriedade.columns[0].type, JSON)
        and estado.attrs[propriedade.key].loaded_value is not NO_VALUE
    ]
    if not colunas:
        return
    condicoes = [
        coluna == valor
        for coluna, valor in zip(estado.mapper.primary_key, estado.identity, strict=True)
    ]
    registro = sessao.execute(
        select(*colunas).select_from(estado.mapper.local_table).where(*condicoes)
    ).first()
    if registro is None:
        raise ElementoIdentidadeInvalido("Registro carregado nao existe mais no banco")
    for indice, coluna in enumerate(colunas):
        chave = estado.mapper.get_property_by_column(coluna).key
        try:
            divergente = canonical_json_bytes(estado.attrs[chave].loaded_value) != canonical_json_bytes(registro[indice])
        except (TypeError, ValueError) as exc:
            raise ElementoIdentidadeInvalido(f"JSON carregado invalido: {chave}") from exc
        if divergente:
            raise ElementoIdentidadeInvalido(
                f"JSON carregado divergente do banco: {chave}; resolva a divergencia antes de continuar"
            )


class RepositorioIdentidadeElementosSQLAlchemy:
    """Persiste snapshots sem commit/rollback; rejeita documentos locais alterados.

    Identidades novas permanecem pendentes, com ID disponivel apos flush do chamador.
    As leituras renovam objetos carregados e usam no_autoflush. O chamador deve
    resolver alteracoes pendentes antes de chamar e controla a transacao.
    A comparacao e o refresh sao consultas separadas: nao fornecem bloqueio
    nem protecao contra concorrencia PostgreSQL.
    """

    def __init__(self, sessao: Session) -> None:
        self.sessao = sessao

    def criar_ou_obter(
        self,
        elemento: ElementoChunkInput,
        *,
        versao_documento_id: int,
        documento_sha256: str,
        config: ChunkingConfig,
        versao_ancora: str = ELEMENT_ANCHOR_VERSION,
        versao_fingerprint: str = ELEMENT_FINGERPRINT_VERSION,
        metadados_operacionais: dict[str, Any] | None = None,
        proveniencia: dict[str, Any] | None = None,
    ) -> DocumentoElementoIdentidade:
        """Cria ou recupera uma identidade após validar o snapshot atual.

        Identidade nova permanece pendente; o chamador controla flush, commit e rollback.
        """
        if not isinstance(elemento, ElementoChunkInput):
            raise TypeError("elemento deve ser ElementoChunkInput")
        if not isinstance(versao_documento_id, int) or isinstance(versao_documento_id, bool):
            raise TypeError("versao_documento_id deve ser inteiro")
        if not isinstance(config, ChunkingConfig):
            raise TypeError("config deve ser ChunkingConfig")
        if versao_ancora not in {ELEMENT_ANCHOR_VERSION, LEGACY_ELEMENT_ANCHOR_VERSION}:
            raise ValueError(f"versão de âncora não suportada: {versao_ancora}")
        if versao_fingerprint != ELEMENT_FINGERPRINT_VERSION:
            raise ValueError(f"versão de fingerprint não suportada: {versao_fingerprint}")
        if config.versao_normalizacao != NORMALIZACAO_ELEMENTO_VERSION:
            raise ValueError(
                f"versão de normalização não suportada: {config.versao_normalizacao}"
            )
        if not isinstance(documento_sha256, str) or re.fullmatch(r"[0-9a-f]{64}", documento_sha256) is None:
            raise ValueError("documento_sha256 deve ser SHA-256 hexadecimal")

        with self.sessao.no_autoflush:
            tabela = DocumentoElementoIdentidade.__table__
            identidade_id = self.sessao.scalar(
                select(tabela.c.id).where(
                    tabela.c.elemento_id == elemento.elemento_id,
                    tabela.c.versao_documento_id == versao_documento_id,
                    tabela.c.versao_ancora == versao_ancora,
                    tabela.c.versao_fingerprint == versao_fingerprint,
                    tabela.c.versao_normalizacao == config.versao_normalizacao,
                )
            )
            chaves = [
                self.sessao.identity_key(DocumentoVersao, versao_documento_id),
                self.sessao.identity_key(DocumentoElemento, elemento.elemento_id),
            ]
            if identidade_id is not None:
                chaves.append(self.sessao.identity_key(DocumentoElementoIdentidade, identidade_id))
            for chave in chaves:
                obj = self.sessao.identity_map.get(chave)
                if obj is None:
                    continue
                _verificar_json_carregado(self.sessao, obj)
                if obj in self.sessao.deleted or self.sessao.is_modified(obj, include_collections=True):
                    raise ElementoIdentidadeInvalido(
                        "Sessao possui alteracoes documentais ou de identidade pendentes"
                    )
            versao = self.sessao.scalar(
                select(DocumentoVersao)
                .where(DocumentoVersao.id == versao_documento_id)
                .execution_options(populate_existing=True)
            )
            origem = None
            if versao is not None:
                origem = self.sessao.scalar(
                    select(DocumentoElemento).where(
                        DocumentoElemento.id == elemento.elemento_id,
                        DocumentoElemento.versao_documento_id == versao_documento_id,
                    ).execution_options(populate_existing=True)
                )
            existente = self.sessao.scalar(
                select(DocumentoElementoIdentidade).where(
                    DocumentoElementoIdentidade.elemento_id == elemento.elemento_id,
                    DocumentoElementoIdentidade.versao_documento_id == versao_documento_id,
                    DocumentoElementoIdentidade.versao_ancora == versao_ancora,
                    DocumentoElementoIdentidade.versao_fingerprint == versao_fingerprint,
                    DocumentoElementoIdentidade.versao_normalizacao
                    == config.versao_normalizacao,
                ).execution_options(populate_existing=True)
            )

        if versao is None:
            raise ElementoIdentidadeInvalido("versão documental inexistente")
        if origem is None:
            raise ElementoIdentidadeInvalido(
                "elemento inexistente ou pertencente a outra versão documental"
            )
        if versao.sha256 != documento_sha256:
            raise ElementoIdentidadeInvalido(
                "documento_sha256 diverge da versão documental persistida"
            )

        atual = construir_elemento_chunk_input(origem, config=config)
        descritor = atual.descritor
        if descritor is None:
            raise ElementoIdentidadeInvalido("elemento não possui descritor estrutural")
        conteudo_hash = calcular_element_content_hash(elemento.conteudo_normalizado)
        if conteudo_hash != elemento.identidade.element_content_hash:
            raise ElementoIdentidadeInvalido("conteúdo não corresponde ao hash informado")
        if atual.conteudo_normalizado != elemento.conteudo_normalizado:
            raise ElementoIdentidadeInvalido(
                "conteúdo normalizado diverge do elemento documental atual"
            )

        if versao_ancora == ELEMENT_ANCHOR_VERSION:
            anchor = atual.identidade.element_anchor
        else:
            anchor = calcular_element_anchor_v1(descritor)
        content_hash = calcular_element_content_hash(atual.conteudo_normalizado)
        fingerprint = calcular_element_fingerprint(anchor, content_hash)
        if (
            elemento.identidade.element_anchor != anchor
            or elemento.identidade.element_content_hash != content_hash
            or elemento.identidade.element_fingerprint != fingerprint
        ):
            raise ElementoIdentidadeInvalido(
                "identidade informada diverge do elemento documental atual"
            )

        descritor_snapshot = representar_descritor_canonico(descritor, versao=versao_ancora)
        operacionais = (
            dict(descritor.metadados_operacionais)
            if metadados_operacionais is None
            else dict(metadados_operacionais)
        )
        origem_snapshot = {} if proveniencia is None else dict(proveniencia)
        valores = {
            "elemento_id": origem.id,
            "versao_documento_id": versao_documento_id,
            "versao_ancora": versao_ancora,
            "versao_fingerprint": versao_fingerprint,
            "versao_normalizacao": config.versao_normalizacao,
            "element_anchor": anchor,
            "element_content_hash": content_hash,
            "element_fingerprint": fingerprint,
            "descritor_canonico": descritor_snapshot,
            "conteudo_normalizado": atual.conteudo_normalizado,
            "nivel_confianca": atual.identidade.nivel_confianca.value,
            "justificativa_confianca": atual.identidade.justificativa_confianca,
            "metadados_operacionais": operacionais,
            "proveniencia": origem_snapshot,
            "documento_sha256_snapshot": versao.sha256,
        }
        pendentes = [
            item for item in self.sessao.new
            if isinstance(item, DocumentoElementoIdentidade)
            and item.elemento_id == origem.id
            and item.versao_documento_id == versao_documento_id
            and item.versao_ancora == versao_ancora
            and item.versao_fingerprint == versao_fingerprint
            and item.versao_normalizacao == config.versao_normalizacao
        ]
        if len(pendentes) > 1 or (pendentes and existente is not None):
            raise ConflitoIdentidadeElemento("Identidades duplicadas para a mesma chave natural")
        if pendentes:
            existente = pendentes[0]
        if existente is not None:
            campos_identidade = (
                "element_anchor",
                "element_content_hash",
                "element_fingerprint",
                "descritor_canonico",
                "conteudo_normalizado",
                "documento_sha256_snapshot",
            )
            if any(getattr(existente, campo) != valores[campo] for campo in campos_identidade):
                raise ConflitoIdentidadeElemento(
                    "identidade existente possui snapshot ou hash divergente"
                )
            return existente

        identidade = DocumentoElementoIdentidade(**valores)
        self.sessao.add(identidade)
        return identidade
