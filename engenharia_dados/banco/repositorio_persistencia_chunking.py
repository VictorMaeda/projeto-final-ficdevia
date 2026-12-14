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

from sqlalchemy import DateTime, inspect, select
from sqlalchemy.orm import Session
from sqlalchemy.orm.attributes import NO_VALUE

from engenharia_dados.identidade.chunking import (
    calcular_generation_id,
    representar_span_para_proveniencia,
)
from engenharia_dados.identidade.contratos_chunking import (
    ChunkingInput,
    ChunkingResult,
    EstadoChunking,
    PapelSpan,
    _exigir_hash,
)
from engenharia_dados.identidade.mapeamento_persistencia_chunking import (
    ResultadoMapeado,
    _validar_json,
    mapear_resultado_chunking,
)
from engenharia_dados.identidade.serializacao_canonica import canonical_json_bytes, sha256_canonical

from .contratos_repositorio_chunking import (
    ConflitoIdempotenciaChunking,
    EntradaPersistenciaChunking,
    EstadoGeracaoChunkingInvalido,
    GeracaoChunkingNaoEncontrada,
    IntegridadeChunkingInvalida,
    PosseChunking,
    RepositorioPersistenciaChunking,
    ResultadoPersistenciaChunking,
    VersaoDocumentoIncompativel,
)
from .materializacao_chunking import materializar_resultado_mapeado
from .modelos_chunking import (
    DocumentoChunk,
    DocumentoChunkSpan,
    DocumentoGeracaoChunking,
    DocumentoGeracaoChunkingTentativa,
)
from .modelos_dados import DocumentoElemento, DocumentoVersao, FonteAcervo
from .repositorio_chunking import LeaseRepository


class RepositorioPersistenciaChunkingSQLAlchemy(RepositorioPersistenciaChunking):
    """Valida entradas antes da futura persistência transacional.

    Os métodos desta etapa não executam escritas, ``flush``, ``commit`` ou
    ``rollback``. A sessão é consultada sob ``no_autoflush`` para que a
    validação não persista alterações pendentes incidentalmente.
    """

    def __init__(self, sessao: Session) -> None:
        self.sessao = sessao

    def criar_ou_obter_geracao(
        self,
        entrada: ChunkingInput,
        *,
        estrategia_versao: str,
        versao_algoritmo: str,
        versao_serializacao: str,
        contrato_identidade: str,
    ) -> DocumentoGeracaoChunking:
        """Cria ou recupera uma geração após validar sua identidade documental.

        A operação não adquire lease nem confirma a transação. Consultas e
        validações ocorrem sob ``no_autoflush``; o ``flush`` só acontece para
        uma geração nova, depois de todas as verificações. Conflitos de
        inserção concorrente devem ser tratados pelo chamador com rollback.
        """
        if not isinstance(entrada, ChunkingInput):
            raise TypeError("entrada deve ser ChunkingInput")
        for nome, valor in (
            ("estrategia_versao", estrategia_versao),
            ("versao_algoritmo", versao_algoritmo),
            ("versao_serializacao", versao_serializacao),
            ("contrato_identidade", contrato_identidade),
        ):
            if not isinstance(valor, str) or not valor.strip():
                raise ValueError(f"{nome} deve ser texto não vazio")
        if estrategia_versao != entrada.config.estrategia_versao:
            raise IntegridadeChunkingInvalida("estratégia divergente da configuração")
        if versao_algoritmo != entrada.config.versao_algoritmo:
            raise IntegridadeChunkingInvalida("algoritmo divergente da configuração")

        input_hash = entrada.input_hash
        config_canonica = entrada.config.representacao_canonica()
        config_hash = entrada.config.config_hash
        generation_id = calcular_generation_id(input_hash, config_hash)

        with self.sessao.no_autoflush:
            versao = self.sessao.get(DocumentoVersao, entrada.versao_documento_id)
            fonte = (
                None
                if versao is None
                else self.sessao.get(FonteAcervo, versao.fonte_id)
            )
            existentes = {
                elemento.id: elemento
                for elemento in self.sessao.scalars(
                    select(DocumentoElemento).where(
                        DocumentoElemento.versao_documento_id == entrada.versao_documento_id
                    )
                ).all()
            } if versao is not None else {}
            geracao = self.sessao.scalar(
                select(DocumentoGeracaoChunking).where(
                    DocumentoGeracaoChunking.generation_id == generation_id
                )
            )

        if versao is None:
            raise VersaoDocumentoIncompativel("versão documental não encontrada")
        if fonte is None:
            raise VersaoDocumentoIncompativel("fonte documental não encontrada")
        if entrada.documento_sha256 != versao.sha256:
            raise VersaoDocumentoIncompativel(
                "documento_sha256 diverge do SHA-256 da versão documental"
            )

        ids_entrada = {elemento.elemento_id for elemento in entrada.elementos}
        if ids_entrada != set(existentes):
            raise VersaoDocumentoIncompativel(
                "elementos da entrada não correspondem integralmente à versão"
            )
        ordem_persistida = [
            elemento.id
            for elemento in sorted(existentes.values(), key=lambda item: item.ordem)
        ]
        if [elemento.elemento_id for elemento in entrada.elementos] != ordem_persistida:
            raise VersaoDocumentoIncompativel(
                "ordem dos elementos da entrada diverge da versão persistida"
            )
        # ``DocumentoElemento.elemento_hash`` é o hash legado dos extratores
        # (contexto + texto), enquanto ``element_fingerprint`` pertence ao
        # contrato estrutural do chunking. Sem os mesmos dados do extrator não
        # há equivalência comprovável; a validação limita-se a existência,
        # versão e ordem dos elementos.

        valores_identidade = {
            "generation_id": generation_id,
            "versao_documento_id": versao.id,
            "estrategia_versao": estrategia_versao,
            "versao_algoritmo": versao_algoritmo,
            "config_canonica": config_canonica,
            "config_hash": config_hash,
            "input_hash": input_hash,
            "versao_serializacao": versao_serializacao,
            "contrato_identidade": contrato_identidade,
        }
        if geracao is not None:
            if any(
                getattr(geracao, campo) != valor
                for campo, valor in valores_identidade.items()
            ):
                raise ConflitoIdempotenciaChunking(
                    "generation_id já existe com identidade divergente"
                )
            return geracao

        geracao = DocumentoGeracaoChunking(**valores_identidade, estado="pendente")
        self.sessao.add(geracao)
        self.sessao.flush()
        return geracao

    def validar_entrada(
        self,
        entrada: EntradaPersistenciaChunking,
        *,
        geracao_bloqueada: DocumentoGeracaoChunking | None = None,
    ) -> None:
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
            geracao = (
                geracao_bloqueada
                if geracao_bloqueada is not None
                else self.sessao.get(DocumentoGeracaoChunking, posse.geracao_id)
            )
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

    def validar_posse(self, posse: PosseChunking) -> DocumentoGeracaoChunking:
        """Valida na sessão do chamador, sem flush ou controle transacional.

        Geração e tentativa não devem ter alterações ORM pendentes: a consulta
        bloqueante usa populate_existing e pode substituir esses valores locais.
        O chamador mantém a transação aberta e controla commit e rollback.
        """
        with self.sessao.no_autoflush:
            return LeaseRepository(self.sessao).validar_posse(posse)

    @staticmethod
    def _validar_consistencia_geracao(
        geracao_bloqueada: DocumentoGeracaoChunking,
        entrada: EntradaPersistenciaChunking,
        mapeamento: ResultadoMapeado,
    ) -> None:
        """Compara dados já carregados, sem validar posse ou acessar o banco.

        O chamador deve fornecer a geração bloqueada na mesma transação. O SHA
        documental não está disponível na entrada, e os contadores da geração
        ainda podem ser provisórios. A semântica de contrato_identidade da
        geração não está especificada como contrato de ID de chunk.
        """
        geracao = geracao_bloqueada
        resultado = entrada.resultado

        campos = {"id", "generation_id", "versao_documento_id", "input_hash", "config_hash",
                  "config_canonica", "estrategia_versao", "versao_algoritmo"}
        if inspect(geracao).unloaded & campos:
            raise IntegridadeChunkingInvalida("geração contém atributos não carregados")

        def exigir(condicao: bool, campo: str) -> None:
            if not condicao:
                raise IntegridadeChunkingInvalida(f"{campo} divergente")

        exigir(geracao.id == entrada.posse.geracao_id, "geracao_id")
        exigir(geracao.generation_id == entrada.posse.generation_id == resultado.generation_id
               == mapeamento["generation_id"], "generation_id")
        if geracao.versao_documento_id != entrada.versao_documento_id:
            raise VersaoDocumentoIncompativel("versão documental divergente")
        exigir(resultado.input_hash is not None and geracao.input_hash == resultado.input_hash
               == mapeamento["input_hash"], "input_hash")
        exigir(geracao.config_hash == resultado.config.config_hash == mapeamento["config_hash"], "config_hash")
        try:
            exigir(canonical_json_bytes(geracao.config_canonica)
                   == canonical_json_bytes(resultado.config.representacao_canonica())
                   == canonical_json_bytes(mapeamento["config_canonica"]), "config_canonica")
        except (TypeError, ValueError, UnicodeError) as exc:
            raise IntegridadeChunkingInvalida("config_canonica inválida") from exc
        for campo in ("estrategia_versao", "versao_algoritmo"):
            exigir(getattr(geracao, campo) == getattr(resultado.config, campo) == mapeamento[campo], campo)
        exigir(resultado.contrato_chunk_id is not None
               and resultado.contrato_chunk_id == mapeamento["contrato_chunk_id"], "contrato_chunk_id")
        chunks = mapeamento["chunks"]
        exigir(type(mapeamento["quantidade_chunks"]) is int
               and mapeamento["quantidade_chunks"] == len(chunks) == len(resultado.drafts), "quantidade_chunks")
        exigir(type(mapeamento["quantidade_spans"]) is int
               and mapeamento["quantidade_spans"] == sum(len(chunk["spans"]) for chunk in chunks),
               "quantidade_spans")
        for ordem, (chunk, draft) in enumerate(zip(chunks, resultado.drafts, strict=True)):
            exigir(chunk["geracao_id"] == geracao.id, "chunk.geracao_id")
            if chunk["versao_documento_id"] != geracao.versao_documento_id:
                raise VersaoDocumentoIncompativel("versão documental do chunk divergente")
            exigir(chunk["ordem_apresentacao"] == ordem, "chunk.ordem_apresentacao")
            exigir(chunk["config_hash"] == mapeamento["config_hash"] == draft.config_hash, "chunk.config_hash")
            exigir(chunk["contrato_identidade"] == mapeamento["contrato_chunk_id"], "chunk.contrato_identidade")
            exigir(chunk["chunk_id"] == draft.chunk_id and chunk["chunk_fingerprint"] == draft.chunk_fingerprint,
                   "chunk.identidade")
            exigir(chunk["metadados"]["estrategia_versao"] == mapeamento["estrategia_versao"]
                   and chunk["metadados"]["versao_algoritmo"] == mapeamento["versao_algoritmo"],
                   "chunk.metadados")
            exigir(len(chunk["spans"]) == len(draft.spans), "chunk.spans")
            for ordem_span, (span, fonte) in enumerate(zip(chunk["spans"], draft.spans, strict=True)):
                if span["versao_documento_id"] != geracao.versao_documento_id:
                    raise VersaoDocumentoIncompativel("versão documental do span divergente")
                exigir(span["ordem_span"] == ordem_span and span["elemento_id"] == fonte.elemento_id
                       and span["element_anchor"] == fonte.element_anchor, "span.identidade")

    @staticmethod
    def _validar_fidelidade_mapeamento(
        entrada: EntradaPersistenciaChunking, mapeamento: ResultadoMapeado
    ) -> None:
        """Compara toda a saída JSON com o mapeamento produzido da entrada original.

        A posse e o vínculo documental devem ser validados separadamente; esta
        função não autentica o resultado nem acessa a sessão ou o banco.
        """
        try:
            esperado = mapear_resultado_chunking(
                entrada.resultado,
                geracao_id=entrada.posse.geracao_id,
                generation_id=entrada.posse.generation_id,
                versao_documento_id=entrada.versao_documento_id,
            )
            _validar_json(mapeamento)
            corresponde = canonical_json_bytes(mapeamento) == canonical_json_bytes(esperado)
        except (TypeError, ValueError, UnicodeError, RecursionError) as exc:
            raise IntegridadeChunkingInvalida("mapeamento inválido para verificação de fidelidade") from exc
        if not corresponde:
            raise IntegridadeChunkingInvalida("mapeamento diverge do resultado original")

    def _adicionar_mapeamento_materializado(
        self,
        geracao_bloqueada: DocumentoGeracaoChunking,
        mapeamento: ResultadoMapeado,
    ) -> None:
        """Adiciona chunks e spans à unidade de trabalho do chamador.

        A materialização integral acontece antes de qualquer ``add``. Os spans
        são incluídos pelo cascade da relação ``DocumentoChunk.spans``. Esta
        operação não executa flush, commit ou rollback.
        """
        materializado = materializar_resultado_mapeado(mapeamento)
        if any(
            chunk.geracao_id != geracao_bloqueada.id
            for chunk in materializado.chunks
        ):
            raise IntegridadeChunkingInvalida(
                "chunk materializado não pertence à geração bloqueada"
            )
        self.sessao.add_all(materializado.chunks)

    def _obter_geracao_concluida_para_reconhecimento(
        self, generation_id: str
    ) -> DocumentoGeracaoChunking:
        """Obtém uma geração concluída sob lock, sem adquirir posse.

        A leitura Core anterior ao ``populate_existing`` protege objetos já
        carregados: alterações escalares ou mutações JSON que não sejam
        reconhecidas pelo dirty tracking não podem ser descartadas. Uma
        divergência entre a linha persistida e o objeto da sessão é rejeitada
        de forma conservadora; o chamador deve expirar ou recarregar o objeto
        explicitamente antes de tentar novamente.
        """
        if not isinstance(generation_id, str) or not generation_id.strip():
            raise ValueError("generation_id deve ser texto não vazio")

        tabela = DocumentoGeracaoChunking.__table__
        with self.sessao.no_autoflush:
            for objeto in (*self.sessao.new, *self.sessao.deleted):
                if not isinstance(objeto, DocumentoGeracaoChunking):
                    continue
                valor_carregado = inspect(objeto).attrs.generation_id.loaded_value
                if valor_carregado is NO_VALUE:
                    raise IntegridadeChunkingInvalida(
                        "geração pendente não possui generation_id carregado"
                    )
                if valor_carregado == generation_id:
                    raise IntegridadeChunkingInvalida(
                        "geração possui inserção ou exclusão pendente"
                    )

            linha = self.sessao.execute(
                select(tabela).where(tabela.c.generation_id == generation_id)
            ).mappings().one_or_none()
            if linha is None:
                raise GeracaoChunkingNaoEncontrada(
                    "geração não encontrada para reconhecimento"
                )

            estado = inspect(DocumentoGeracaoChunking)
            existente = next(
                (
                    objeto
                    for objeto in self.sessao.identity_map.values()
                    if isinstance(objeto, DocumentoGeracaoChunking)
                    and inspect(objeto).identity == (linha["id"],)
                ),
                None,
            )
            if existente is not None:
                if self.sessao.is_modified(existente, include_collections=True):
                    raise IntegridadeChunkingInvalida(
                        "geração possui alterações locais pendentes"
                    )
                for coluna in estado.columns:
                    if isinstance(coluna.type, DateTime):
                        continue
                    if coluna.key in inspect(existente).unloaded:
                        continue
                    atual = getattr(existente, coluna.key)
                    persistido = linha[coluna.key]
                    if isinstance(atual, (dict, list)) or isinstance(
                        persistido, (dict, list)
                    ):
                        if canonical_json_bytes(atual) != canonical_json_bytes(persistido):
                            raise IntegridadeChunkingInvalida(
                                f"geração diverge da linha persistida: {coluna.key}"
                            )
                    elif type(atual) is not type(persistido) or atual != persistido:
                        raise IntegridadeChunkingInvalida(
                            f"geração diverge da linha persistida: {coluna.key}"
                        )

            geracao = self.sessao.scalar(
                select(DocumentoGeracaoChunking)
                .where(DocumentoGeracaoChunking.generation_id == generation_id)
                .with_for_update()
                .execution_options(populate_existing=True)
            )

        if geracao is None:
            raise GeracaoChunkingNaoEncontrada(
                "geração não encontrada para reconhecimento"
            )
        if geracao.estado != "concluida":
            raise EstadoGeracaoChunkingInvalido(
                "somente gerações concluídas podem ser reconhecidas"
            )
        return geracao

    @staticmethod
    def _valores_persistidos_iguais(esquerdo: Any, direito: Any) -> bool:
        """Compara valores preservando tipos JSON e ordem de listas."""
        if isinstance(esquerdo, (dict, list)) or isinstance(direito, (dict, list)):
            try:
                return canonical_json_bytes(esquerdo) == canonical_json_bytes(direito)
            except (TypeError, ValueError):
                return False
        return type(esquerdo) is type(direito) and esquerdo == direito

    def _comparar_registros_persistidos_com_resultado(
        self,
        geracao_bloqueada: DocumentoGeracaoChunking,
        entrada: EntradaPersistenciaChunking,
        mapeamento: ResultadoMapeado,
        *,
        exigir_estado_concluida: bool = True,
    ) -> None:
        """Compara filhos persistidos com o resultado, sem qualquer escrita."""
        if not isinstance(geracao_bloqueada, DocumentoGeracaoChunking):
            raise TypeError("geracao_bloqueada deve ser DocumentoGeracaoChunking")
        if not isinstance(entrada, EntradaPersistenciaChunking):
            raise TypeError("entrada deve ser EntradaPersistenciaChunking")
        if not isinstance(mapeamento, dict):
            raise TypeError("mapeamento deve ser ResultadoMapeado")

        def exigir(condicao: bool, campo: str) -> None:
            if not condicao:
                raise IntegridadeChunkingInvalida(f"{campo} divergente")

        with self.sessao.no_autoflush:
            exigir(geracao_bloqueada.id == entrada.posse.geracao_id, "geracao_id")
            exigir(
                geracao_bloqueada.generation_id
                == entrada.posse.generation_id
                == mapeamento["generation_id"],
                "generation_id",
            )
            if geracao_bloqueada.versao_documento_id != entrada.versao_documento_id:
                raise VersaoDocumentoIncompativel("versão documental divergente")
            exigir(geracao_bloqueada.input_hash == mapeamento["input_hash"], "input_hash")
            exigir(geracao_bloqueada.config_hash == mapeamento["config_hash"], "config_hash")
            exigir(
                self._valores_persistidos_iguais(
                    geracao_bloqueada.config_canonica, mapeamento["config_canonica"]
                ),
                "config_canonica",
            )
            exigir(
                geracao_bloqueada.estrategia_versao == mapeamento["estrategia_versao"],
                "estrategia_versao",
            )
            exigir(
                geracao_bloqueada.versao_algoritmo == mapeamento["versao_algoritmo"],
                "versao_algoritmo",
            )
            if exigir_estado_concluida:
                exigir(
                    geracao_bloqueada.estado == "concluida",
                    "estado da geração",
                )
            for objeto in (*self.sessao.new, *self.sessao.dirty, *self.sessao.deleted):
                if not isinstance(objeto, DocumentoChunk):
                    continue
                valor = inspect(objeto).attrs.geracao_id.loaded_value
                if valor is NO_VALUE or valor == geracao_bloqueada.id:
                    raise IntegridadeChunkingInvalida(
                        "chunk relacionado possui alteração pendente"
                    )

            chunks_persistidos = list(
                self.sessao.execute(
                    select(DocumentoChunk.__table__)
                    .where(DocumentoChunk.geracao_id == geracao_bloqueada.id)
                    .order_by(DocumentoChunk.ordem_apresentacao)
                ).mappings()
            )
            if len(chunks_persistidos) != mapeamento["quantidade_chunks"]:
                raise IntegridadeChunkingInvalida("quantidade de chunks divergente")

            spans_persistidos: list[DocumentoChunkSpan] = []
            if chunks_persistidos:
                ids_tecnicos = [chunk["id"] for chunk in chunks_persistidos]
                for objeto in (*self.sessao.new, *self.sessao.dirty, *self.sessao.deleted):
                    if not isinstance(objeto, DocumentoChunkSpan):
                        continue
                    valor = inspect(objeto).attrs.documento_chunk_id.loaded_value
                    if valor is NO_VALUE or valor in ids_tecnicos:
                        raise IntegridadeChunkingInvalida(
                            "span relacionado possui alteração pendente"
                        )
                spans_persistidos = list(
                    self.sessao.execute(
                        select(DocumentoChunkSpan.__table__)
                        .where(DocumentoChunkSpan.documento_chunk_id.in_(ids_tecnicos))
                        .order_by(
                            DocumentoChunkSpan.documento_chunk_id,
                            DocumentoChunkSpan.ordem_span,
                        )
                    ).mappings()
                )
            if len(spans_persistidos) != mapeamento["quantidade_spans"]:
                raise IntegridadeChunkingInvalida("quantidade de spans divergente")

            esperados = mapeamento["chunks"]
            if len(esperados) != len(chunks_persistidos):
                raise IntegridadeChunkingInvalida("lista de chunks divergente")
            spans_por_chunk: dict[int, list[DocumentoChunkSpan]] = {}
            for span in spans_persistidos:
                spans_por_chunk.setdefault(span["documento_chunk_id"], []).append(span)

            campos_chunk = (
                "geracao_id", "versao_documento_id", "chunk_id", "chunk_fingerprint",
                "conteudo_indexavel", "conteudo_hash", "config_hash",
                "ordem_apresentacao", "tipo_semantico", "secao", "contrato_identidade",
                "metadados",
            )
            campos_span = (
                "versao_documento_id", "ordem_span", "papel", "elemento_id",
                "element_anchor", "localizacao", "offset_original_inicio",
                "offset_original_fim", "offset_normalizado_inicio", "offset_normalizado_fim",
                "unidade_offset", "hash_segmento_origem", "hash_conteudo_normalizado",
                "parcial", "offsets_mapeados", "metadados_mapeamento",
            )
            for esperado, persistido in zip(esperados, chunks_persistidos, strict=True):
                valores_esperados = {
                    "geracao_id": esperado["geracao_id"],
                    "versao_documento_id": esperado["versao_documento_id"],
                    **{campo: esperado[campo] for campo in campos_chunk if campo not in {"geracao_id", "versao_documento_id", "metadados"}},
                    "metadados": esperado["metadados"],
                }
                for campo in campos_chunk:
                    if not self._valores_persistidos_iguais(
                        persistido[campo], valores_esperados[campo]
                    ):
                        raise IntegridadeChunkingInvalida(
                            f"chunk divergente: {campo}"
                        )
                esperados_spans = esperado["spans"]
                persistidos_spans = spans_por_chunk.get(persistido["id"], [])
                if len(esperados_spans) != len(persistidos_spans):
                    raise IntegridadeChunkingInvalida("spans do chunk divergentes")
                for esperado_span, persistido_span in zip(
                    esperados_spans, persistidos_spans, strict=True
                ):
                    for campo in campos_span:
                        if not self._valores_persistidos_iguais(
                            persistido_span[campo], esperado_span[campo]
                        ):
                            raise IntegridadeChunkingInvalida(
                                f"span divergente: {campo}"
                            )

    def _validar_reconhecimento_idempotente(
        self, entrada: EntradaPersistenciaChunking
    ) -> None:
        """Valida uma repetição concluída sem posse ou qualquer escrita."""
        if not isinstance(entrada, EntradaPersistenciaChunking):
            raise TypeError("entrada deve ser EntradaPersistenciaChunking")
        with self.sessao.no_autoflush:
            geracao = self._obter_geracao_concluida_para_reconhecimento(
                entrada.resultado.generation_id
            )
            mapeamento = mapear_resultado_chunking(
                entrada.resultado,
                geracao_id=entrada.posse.geracao_id,
                generation_id=entrada.posse.generation_id,
                versao_documento_id=entrada.versao_documento_id,
            )
            self._comparar_registros_persistidos_com_resultado(
                geracao, entrada, mapeamento
            )

    def _reconhecer_idempotente(
        self, entrada: EntradaPersistenciaChunking
    ) -> ResultadoPersistenciaChunking:
        """Retorna o resultado persistido de uma repetição já concluída."""
        if not isinstance(entrada, EntradaPersistenciaChunking):
            raise TypeError("entrada deve ser EntradaPersistenciaChunking")
        with self.sessao.no_autoflush:
            geracao = self._obter_geracao_concluida_para_reconhecimento(
                entrada.resultado.generation_id
            )
            mapeamento = mapear_resultado_chunking(
                entrada.resultado,
                geracao_id=entrada.posse.geracao_id,
                generation_id=entrada.posse.generation_id,
                versao_documento_id=entrada.versao_documento_id,
            )
            self._comparar_registros_persistidos_com_resultado(
                geracao, entrada, mapeamento
            )
            for objeto in (*self.sessao.new, *self.sessao.dirty, *self.sessao.deleted):
                if not isinstance(objeto, DocumentoGeracaoChunkingTentativa):
                    continue
                valor = inspect(objeto).attrs.geracao_id.loaded_value
                if valor is NO_VALUE or valor == geracao.id:
                    raise IntegridadeChunkingInvalida(
                        "tentativa relacionada possui alteração pendente"
                    )
            tentativas = list(
                self.sessao.execute(
                    select(DocumentoGeracaoChunkingTentativa.__table__)
                    .where(
                        DocumentoGeracaoChunkingTentativa.geracao_id == geracao.id,
                        DocumentoGeracaoChunkingTentativa.estado == "concluida",
                    )
                    .order_by(DocumentoGeracaoChunkingTentativa.numero)
                ).mappings()
            )
            if len(tentativas) != 1:
                raise IntegridadeChunkingInvalida(
                    "geração concluída não possui tentativa histórica única"
                )
            tentativa = tentativas[0]
            if (
                tentativa["geracao_id"] != geracao.id
                or tentativa["numero"] != geracao.tentativa_atual
                or tentativa["worker_id"] != geracao.worker_id
                or tentativa["fencing_token"] != geracao.fencing_token
            ):
                raise IntegridadeChunkingInvalida(
                    "tentativa concluída diverge da geração"
                )
            return ResultadoPersistenciaChunking(
                geracao_id=geracao.id,
                generation_id=geracao.generation_id,
                versao_documento_id=geracao.versao_documento_id,
                chunks_persistidos=mapeamento["quantidade_chunks"],
                spans_persistidos=mapeamento["quantidade_spans"],
                worker_id=tentativa["worker_id"],
                fencing_token=tentativa["fencing_token"],
                numero_tentativa=tentativa["numero"],
                estado_final="concluida",
                resultado_idempotente=True,
            )

    def reconhecer_idempotente(
        self, entrada: EntradaPersistenciaChunking
    ) -> ResultadoPersistenciaChunking:
        """Expõe o reconhecimento somente leitura sem duplicar sua lógica."""
        return self._reconhecer_idempotente(entrada)

    def persistir_chunks(self, entrada: EntradaPersistenciaChunking) -> None:
        """Prepara chunks e spans na unidade de trabalho do chamador."""
        if not isinstance(entrada, EntradaPersistenciaChunking):
            raise TypeError("entrada deve ser EntradaPersistenciaChunking")
        geracao_bloqueada = self.validar_posse(entrada.posse)
        if geracao_bloqueada.estado != "processando":
            raise EstadoGeracaoChunkingInvalido(
                "somente gerações em processamento podem receber chunks"
            )
        self.validar_entrada(entrada, geracao_bloqueada=geracao_bloqueada)
        mapeamento = mapear_resultado_chunking(
            entrada.resultado,
            geracao_id=entrada.posse.geracao_id,
            generation_id=entrada.posse.generation_id,
            versao_documento_id=entrada.versao_documento_id,
        )
        self._validar_consistencia_geracao(
            geracao_bloqueada, entrada, mapeamento
        )
        self._validar_fidelidade_mapeamento(entrada, mapeamento)
        with self.sessao.no_autoflush:
            for objeto in (*self.sessao.new, *self.sessao.dirty, *self.sessao.deleted):
                if isinstance(objeto, DocumentoChunk):
                    valor = inspect(objeto).attrs.geracao_id.loaded_value
                    if valor is NO_VALUE or valor == geracao_bloqueada.id:
                        raise IntegridadeChunkingInvalida(
                            "chunk relacionado possui alteração pendente"
                        )
                elif isinstance(objeto, DocumentoChunkSpan):
                    valor = inspect(objeto).attrs.documento_chunk_id.loaded_value
                    if valor is NO_VALUE:
                        raise IntegridadeChunkingInvalida(
                            "span pendente não possui chunk carregado"
                        )
            existente = self.sessao.execute(
                select(DocumentoChunk.id)
                .where(DocumentoChunk.geracao_id == geracao_bloqueada.id)
                .limit(1)
            ).scalar_one_or_none()
            if existente is not None:
                raise ConflitoIdempotenciaChunking(
                    "a geração já possui chunks persistidos"
                )
            self._adicionar_mapeamento_materializado(geracao_bloqueada, mapeamento)

    def _concluir_persistencia_materializada(
        self,
        geracao_bloqueada: DocumentoGeracaoChunking,
        entrada: EntradaPersistenciaChunking,
        mapeamento: ResultadoMapeado,
    ) -> ResultadoPersistenciaChunking:
        """Valida filhos e conclui geração/tentativa na transação do chamador."""
        if geracao_bloqueada.estado != "processando":
            raise EstadoGeracaoChunkingInvalido(
                "somente gerações em processamento podem ser concluídas"
            )
        with self.sessao.no_autoflush:
            tentativa, agora = LeaseRepository(self.sessao).validar_posse_final(
                geracao_bloqueada, entrada.posse
            )
            self._validar_materializacao_pendente(geracao_bloqueada, mapeamento)
            geracao_bloqueada.quantidade_chunks = mapeamento["quantidade_chunks"]
            geracao_bloqueada.quantidade_spans = mapeamento["quantidade_spans"]
            objetos_flush: list[object] = [geracao_bloqueada, tentativa]
            chunks = [
                objeto
                for objeto in self.sessao.new
                if isinstance(objeto, DocumentoChunk)
                and inspect(objeto).attrs.geracao_id.loaded_value == geracao_bloqueada.id
            ]
            objetos_flush.extend(chunks)
            objetos_flush.extend(span for chunk in chunks for span in chunk.spans)
            LeaseRepository(self.sessao).concluir_posse_validada(
                geracao_bloqueada, tentativa, agora, objetos_flush=objetos_flush
            )
            return ResultadoPersistenciaChunking(
                geracao_id=geracao_bloqueada.id,
                generation_id=geracao_bloqueada.generation_id,
                versao_documento_id=geracao_bloqueada.versao_documento_id,
                chunks_persistidos=mapeamento["quantidade_chunks"],
                spans_persistidos=mapeamento["quantidade_spans"],
                worker_id=tentativa.worker_id,
                fencing_token=tentativa.fencing_token,
                numero_tentativa=tentativa.numero,
                estado_final="concluida",
            )

    def _validar_materializacao_pendente(
        self,
        geracao_bloqueada: DocumentoGeracaoChunking,
        mapeamento: ResultadoMapeado,
    ) -> None:
        """Confere objetos transitórios antes do único flush da conclusão."""
        esperado = materializar_resultado_mapeado(mapeamento)
        atuais = [
            objeto
            for objeto in self.sessao.new
            if isinstance(objeto, DocumentoChunk)
            and inspect(objeto).attrs.geracao_id.loaded_value == geracao_bloqueada.id
        ]
        if len(atuais) != len(esperado.chunks):
            raise IntegridadeChunkingInvalida("materialização de chunks divergente")

        campos_chunk = (
            "geracao_id", "versao_documento_id", "chunk_id", "chunk_fingerprint",
            "conteudo_indexavel", "conteudo_hash", "config_hash",
            "ordem_apresentacao", "tipo_semantico", "secao", "contrato_identidade",
            "metadados",
        )
        campos_span = (
            "versao_documento_id", "ordem_span", "papel", "elemento_id",
            "element_anchor", "localizacao", "offset_original_inicio",
            "offset_original_fim", "offset_normalizado_inicio", "offset_normalizado_fim",
            "unidade_offset", "hash_segmento_origem", "hash_conteudo_normalizado",
            "parcial", "offsets_mapeados", "metadados_mapeamento",
        )
        for atual, esperado_chunk in zip(atuais, esperado.chunks, strict=True):
            for campo in campos_chunk:
                if not self._valores_persistidos_iguais(
                    getattr(atual, campo), getattr(esperado_chunk, campo)
                ):
                    raise IntegridadeChunkingInvalida(
                        f"materialização de chunk divergente: {campo}"
                    )
            spans_atuais = list(atual.spans)
            spans_esperados = list(esperado_chunk.spans)
            if len(spans_atuais) != len(spans_esperados):
                raise IntegridadeChunkingInvalida("materialização de spans divergente")
            for span_atual, span_esperado in zip(spans_atuais, spans_esperados, strict=True):
                if span_atual.chunk is not atual:
                    raise IntegridadeChunkingInvalida("span associado ao chunk incorreto")
                for campo in campos_span:
                    if not self._valores_persistidos_iguais(
                        getattr(span_atual, campo), getattr(span_esperado, campo)
                    ):
                        raise IntegridadeChunkingInvalida(
                            f"materialização de span divergente: {campo}"
                        )

    def persistir_e_concluir(
        self, entrada: EntradaPersistenciaChunking
    ) -> ResultadoPersistenciaChunking:
        if not isinstance(entrada, EntradaPersistenciaChunking):
            raise TypeError("entrada deve ser EntradaPersistenciaChunking")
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

        geracao_bloqueada = self.validar_posse(entrada.posse)
        mapeamento = mapear_resultado_chunking(
            resultado,
            geracao_id=entrada.posse.geracao_id,
            generation_id=entrada.posse.generation_id,
            versao_documento_id=entrada.versao_documento_id,
        )
        self._validar_consistencia_geracao(geracao_bloqueada, entrada, mapeamento)
        self._validar_fidelidade_mapeamento(entrada, mapeamento)
        self.validar_entrada(entrada, geracao_bloqueada=geracao_bloqueada)
        with self.sessao.no_autoflush:
            for objeto in (*self.sessao.new, *self.sessao.dirty, *self.sessao.deleted):
                if isinstance(objeto, DocumentoChunk):
                    valor = inspect(objeto).attrs.geracao_id.loaded_value
                    if valor is NO_VALUE or valor == geracao_bloqueada.id:
                        raise IntegridadeChunkingInvalida(
                            "chunk relacionado possui alteração pendente"
                        )
                elif isinstance(objeto, DocumentoChunkSpan):
                    valor = inspect(objeto).attrs.documento_chunk_id.loaded_value
                    if valor is NO_VALUE:
                        raise IntegridadeChunkingInvalida(
                            "span pendente não possui chunk carregado"
                        )
            existente = self.sessao.execute(
                select(DocumentoChunk.id)
                .where(DocumentoChunk.geracao_id == geracao_bloqueada.id)
                .limit(1)
            ).scalar_one_or_none()
            if existente is not None:
                raise ConflitoIdempotenciaChunking(
                    "a geração já possui chunks persistidos"
                )
            self._adicionar_mapeamento_materializado(geracao_bloqueada, mapeamento)
        return self._concluir_persistencia_materializada(
            geracao_bloqueada, entrada, mapeamento
        )

    def obter_geracao(self, generation_id: str) -> DocumentoGeracaoChunking | None:
        raise NotImplementedError("consulta de gerações será implementada depois")

    def listar_chunks_concluidos(self, versao_documento_id: int) -> Sequence[DocumentoChunk]:
        raise NotImplementedError("consulta de chunks concluídos será implementada depois")
