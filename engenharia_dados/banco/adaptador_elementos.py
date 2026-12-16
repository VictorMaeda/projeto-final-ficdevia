"""Adaptação somente leitura de ``DocumentoElemento`` para o RF05."""

from __future__ import annotations

from collections.abc import Iterable
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from engenharia_dados.identidade.contratos_chunking import ChunkingConfig, ElementoChunkInput
from engenharia_dados.identidade.elementos import DescritorElemento, identificar_elemento
from engenharia_dados.identidade.normalizacao import (
    normalizar_conteudo_elemento,
)

from .modelos_dados import DocumentoElemento, DocumentoVersao
from .modelos_identidade_elementos import DocumentoElementoIdentidade


class VersaoDocumentoInexistente(LookupError):
    """A versão solicitada não existe no acervo persistido."""


class ElementosEstruturalmenteAmbiguos(ValueError):
    """Elementos distintos não podem compartilhar a mesma âncora estrutural."""

_METADADOS_ESTRUTURAIS_AUTORIZADOS = frozenset(
    {
        "id_estrutural",
        "artigo",
        "tabela_idx",
        "aba",
        "bloco",
        "tag",
        "paragrafo",
    }
)
_METADADOS_OPERACIONAIS_AUTORIZADOS = frozenset(
    {"ocr", "metodo_ocr", "qualidade_ocr"}
)


def _metadados_estruturais(metadados: dict[str, Any]) -> tuple[tuple[str, Any], ...]:
    if not isinstance(metadados, dict):
        raise TypeError("metadados_origem deve ser um objeto JSON")
    return tuple(
        sorted(
            (chave, valor)
            for chave, valor in metadados.items()
            if chave in _METADADOS_ESTRUTURAIS_AUTORIZADOS
        )
    )


def _metadados_operacionais(metadados: dict[str, Any]) -> tuple[tuple[str, Any], ...]:
    if not isinstance(metadados, dict):
        raise TypeError("metadados_origem deve ser um objeto JSON")
    return tuple(
        sorted(
            (chave, valor)
            for chave, valor in metadados.items()
            if chave in _METADADOS_OPERACIONAIS_AUTORIZADOS
        )
    )


def construir_descritor_elemento(elemento: DocumentoElemento) -> DescritorElemento:
    """Constrói um descritor apenas com localização e metadados estruturais comprováveis."""
    return DescritorElemento(
        tipo_elemento=elemento.tipo_elemento,
        secao_hierarquia=elemento.secao_hierarquia,
        pagina=elemento.pagina,
        linha_inicio=elemento.linha_inicio,
        linha_fim=elemento.linha_fim,
        metadados_estruturais=_metadados_estruturais(elemento.metadados_origem),
        ocorrencia_local=None,
        metadados_operacionais=_metadados_operacionais(elemento.metadados_origem),
    )


def _ordenar_elementos(elementos: Iterable[DocumentoElemento]) -> tuple[DocumentoElemento, ...]:
    ordenados = tuple(sorted(elementos, key=lambda item: (item.ordem, item.id)))
    if any(item.ordem < 1 for item in ordenados):
        raise ValueError("ordem do elemento deve ser positiva")
    if len({item.ordem for item in ordenados}) != len(ordenados):
        raise ValueError("elementos possuem ordem duplicada")
    return ordenados


def construir_elemento_chunk_input(
    elemento: DocumentoElemento,
    *,
    config: ChunkingConfig,
) -> ElementoChunkInput:
    """Converte um elemento usando a versão de normalização da configuração."""
    if not isinstance(config, ChunkingConfig):
        raise TypeError("config deve ser ChunkingConfig")
    if elemento.id is None or elemento.id < 1:
        raise ValueError("elemento persistido deve possuir id positivo")
    descritor = construir_descritor_elemento(elemento)
    conteudo = normalizar_conteudo_elemento(
        elemento.conteudo_texto, versao=config.versao_normalizacao
    )
    if not conteudo.strip():
        raise ValueError("elemento sem conteúdo documental não pode ser adaptado")
    identidade = identificar_elemento(descritor, conteudo)
    return ElementoChunkInput(
        elemento_id=elemento.id,
        identidade=identidade,
        conteudo_normalizado=conteudo,
        descritor=descritor,
    )


def construir_elementos_chunking(
    sessao: Session,
    versao_documento_id: int,
    *,
    config: ChunkingConfig,
    desambiguar_ocorrencias: bool = False,
) -> tuple[ElementoChunkInput, ...]:
    """Carrega uma versão e constrói entradas ordenadas, sem executar escritas.

    A versão do normalizador é obtida exclusivamente de ``config`` para impedir
    que a entrada seja construída com uma política diferente da configuração
    cujo hash será usado no chunking.
    """
    if isinstance(versao_documento_id, bool) or not isinstance(versao_documento_id, int):
        raise TypeError("versao_documento_id deve ser inteiro")
    if versao_documento_id < 1:
        raise ValueError("versao_documento_id deve ser positivo")
    if not isinstance(config, ChunkingConfig):
        raise TypeError("config deve ser ChunkingConfig")
    with sessao.no_autoflush:
        versao = sessao.scalar(
            select(DocumentoVersao).where(DocumentoVersao.id == versao_documento_id)
        )
        if versao is None:
            raise VersaoDocumentoInexistente(
                f"versao_documento_id inexistente: {versao_documento_id}"
            )
        elementos = sessao.scalars(
            select(DocumentoElemento).where(
                DocumentoElemento.versao_documento_id == versao_documento_id
            )
        ).all()
    ordenados = _ordenar_elementos(elementos)
    resultado = tuple(construir_elemento_chunk_input(item, config=config) for item in ordenados)
    if desambiguar_ocorrencias:
        contagem_ancora: dict[str, int] = {}
        for item in resultado:
            ancora = item.identidade.element_anchor
            contagem_ancora[ancora] = contagem_ancora.get(ancora, 0) + 1
        if any(qtd > 1 for qtd in contagem_ancora.values()):
            ocorrencias_por_ancora: dict[str, int] = {}
            desambiguados: list[ElementoChunkInput] = []
            for item in resultado:
                ancora_base = item.identidade.element_anchor
                if contagem_ancora[ancora_base] > 1:
                    ocorrencia = ocorrencias_por_ancora.get(ancora_base, 0) + 1
                    ocorrencias_por_ancora[ancora_base] = ocorrencia
                    descritor = DescritorElemento(
                        tipo_elemento=item.descritor.tipo_elemento,
                        secao_hierarquia=item.descritor.secao_hierarquia,
                        pagina=item.descritor.pagina,
                        linha_inicio=item.descritor.linha_inicio,
                        linha_fim=item.descritor.linha_fim,
                        metadados_estruturais=item.descritor.metadados_estruturais,
                        ocorrencia_local=ocorrencia,
                        metadados_operacionais=item.descritor.metadados_operacionais,
                    )
                    identidade = identificar_elemento(descritor, item.conteudo_normalizado)
                    desambiguados.append(
                        ElementoChunkInput(
                            elemento_id=item.elemento_id,
                            identidade=identidade,
                            conteudo_normalizado=item.conteudo_normalizado,
                            descritor=descritor,
                        )
                    )
                else:
                    desambiguados.append(item)
            resultado = tuple(desambiguados)

    por_ancora: dict[str, int] = {}
    for item in resultado:
        anterior = por_ancora.setdefault(item.identidade.element_anchor, item.elemento_id)
        if anterior != item.elemento_id:
            raise ElementosEstruturalmenteAmbiguos(
                "elementos distintos compartilham a mesma âncora estrutural"
            )
    return resultado


def construir_e_persistir_identidades_chunking(
    sessao: Session,
    versao_documento_id: int,
    *,
    config: ChunkingConfig,
    documento_sha256: str,
    metadados_operacionais: dict[str, Any] | None = None,
    proveniencia: dict[str, Any] | None = None,
) -> tuple[DocumentoElementoIdentidade, ...]:
    """Constrói entradas e persiste identidades pela interface explícita.

    ``construir_elementos_chunking`` continua sendo somente leitura. Esta função
    torna a escrita opt-in e deixa commit/rollback sob responsabilidade do chamador.
    """
    from .repositorio_identidade_elementos import RepositorioIdentidadeElementosSQLAlchemy

    entradas = construir_elementos_chunking(
        sessao, versao_documento_id, config=config
    )
    repositorio = RepositorioIdentidadeElementosSQLAlchemy(sessao)
    return tuple(
        repositorio.criar_ou_obter(
            entrada,
            versao_documento_id=versao_documento_id,
            documento_sha256=documento_sha256,
            config=config,
            metadados_operacionais=metadados_operacionais,
            proveniencia=proveniencia,
        )
        for entrada in entradas
    )
