# Repositorios idempotentes para catalogo, acervo estruturado, auditoria/DLQ e camada Gold
import hashlib
import json
from datetime import UTC, date, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from engenharia_dados.banco.modelos_dados import (
    DimDre,
    DimEscolaMt,
    DimProjetoSeduc,
    DimServicoSeduc,
    DocumentoElemento,
    DocumentoVersao,
    FatoAgendaSecretario,
    FatoCensoEscolarMt,
    FatoContratacaoPncp,
    FatoFndeMatriculaFundebSeduc,
    FatoFndeRepasseSeduc,
    FatoFndeSiopeSeduc,
    FatoOrcamentoSeduc,
    FatoSolicitacaoMetrica,
    FonteAcervo,
    PipelineExecucao,
    RegistroDLQ,
)


class RepositorioCatalogo:
    """Mantem catalogo documental (Secao 6) e versoes de arquivos sem duplicacao."""

    def __init__(self, sessao: Session) -> None:
        self.sessao = sessao

    def upsert_fonte(
        self,
        *,
        codigo_documento: str,
        titulo: str,
        orgao: str,
        tipo: str,
        formato: str,
        url_origem: str | None = None,
        data_publicacao: date | None = None,
        data_acesso: date | None = None,
        versao_atual: str = "1.0",
        status_vigencia: str = "vigente",
        autorizado: bool = True,
        servicos_relacionados: list[str] | None = None,
        finalidade: str | None = None,
        observacoes: str | None = None,
    ) -> FonteAcervo:
        existente = self.sessao.scalar(
            select(FonteAcervo).where(FonteAcervo.codigo_documento == codigo_documento)
        )
        if existente is None:
            existente = FonteAcervo(
                codigo_documento=codigo_documento,
                titulo=titulo,
                orgao=orgao,
                tipo=tipo,
                formato=formato,
                url_origem=url_origem,
                data_publicacao=data_publicacao,
                data_acesso=data_acesso,
                versao_atual=versao_atual,
                status_vigencia=status_vigencia,
                autorizado=autorizado,
                servicos_relacionados=list(servicos_relacionados or []),
                finalidade=finalidade,
                observacoes=observacoes,
            )
            self.sessao.add(existente)
            self.sessao.flush()
            return existente

        existente.titulo = titulo
        existente.orgao = orgao
        existente.tipo = tipo
        existente.formato = formato
        existente.url_origem = url_origem
        existente.data_publicacao = data_publicacao
        existente.data_acesso = data_acesso
        existente.versao_atual = versao_atual
        existente.status_vigencia = status_vigencia
        existente.autorizado = autorizado
        existente.servicos_relacionados = list(servicos_relacionados or [])
        existente.finalidade = finalidade
        existente.observacoes = observacoes
        self.sessao.flush()
        return existente

    def registrar_versao_documento(
        self,
        *,
        fonte: FonteAcervo,
        sha256: str,
        caminho_silo: str,
        tamanho_bytes: int,
        metodo_extracao: str,
        pii_detectado: bool = False,
        nao_confiavel: bool = True,
    ) -> tuple[DocumentoVersao, bool]:
        """Retorna (versao, criada_agora). Se SHA-256 ja existir na fonte, nao duplica."""
        existente = self.sessao.scalar(
            select(DocumentoVersao).where(
                DocumentoVersao.fonte_id == fonte.id,
                DocumentoVersao.sha256 == sha256,
            )
        )
        if existente is not None:
            return existente, False

        versoes_atuais = self.sessao.scalars(
            select(DocumentoVersao).where(DocumentoVersao.fonte_id == fonte.id)
        ).all()
        proximo_numero = max((v.numero_versao for v in versoes_atuais), default=0) + 1
        for anterior in versoes_atuais:
            anterior.vigente = False

        nova = DocumentoVersao(
            fonte_id=fonte.id,
            numero_versao=proximo_numero,
            sha256=sha256,
            caminho_silo=caminho_silo,
            tamanho_bytes=tamanho_bytes,
            metodo_extracao=metodo_extracao,
            vigente=fonte.status_vigencia == "vigente",
            nao_confiavel=nao_confiavel,
            pii_detectado=pii_detectado,
            processado_em=datetime.now(UTC),
        )
        self.sessao.add(nova)
        self.sessao.flush()
        return nova, True


class RepositorioAcervoEstruturado:
    """Grava elementos extraidos com proveniencia e hash sem duplicar na mesma versao."""

    def __init__(self, sessao: Session) -> None:
        self.sessao = sessao

    def salvar_elementos_idempotente(
        self,
        versao: DocumentoVersao,
        elementos: list[dict[str, Any]],
    ) -> int:
        ja_existem = self.sessao.scalar(
            select(DocumentoElemento.id)
            .where(DocumentoElemento.versao_documento_id == versao.id)
            .limit(1)
        )
        if ja_existem is not None:
            return 0

        gravados = 0
        for idx, item in enumerate(elementos, start=1):
            secao = item.get("secao_hierarquia")
            texto_el = (item["conteudo_texto"] or "").replace("\x00", "")
            registro = DocumentoElemento(
                versao_documento_id=versao.id,
                ordem=item.get("ordem", idx),
                tipo_elemento=item["tipo_elemento"],
                secao_hierarquia=secao.replace("\x00", "")[:500] if secao else None,
                pagina=item.get("pagina"),
                linha_inicio=item.get("linha_inicio"),
                linha_fim=item.get("linha_fim"),
                conteudo_texto=texto_el,
                dados_tabela_json=item.get("dados_tabela_json"),
                elemento_hash=item["elemento_hash"],
                metadados_origem=dict(item.get("metadados_origem") or {}),
            )
            self.sessao.add(registro)
            gravados += 1
        self.sessao.flush()
        return gravados

    def _upsert_por_chave_natural(
        self,
        modelo_cls: type[Any],
        registros: list[dict[str, Any]],
    ) -> tuple[int, int]:
        """Executa UPSERT idempotente em lote comparando chave_natural e row_hash."""
        dedup: dict[str, dict[str, Any]] = {}
        for item in registros:
            dedup[item["chave_natural"]] = item

        gravados = 0
        ignorados = 0
        for item in dedup.values():
            existente = self.sessao.scalar(
                select(modelo_cls).where(modelo_cls.chave_natural == item["chave_natural"])
            )
            if existente is None:
                self.sessao.add(modelo_cls(**item))
                gravados += 1
            elif existente.row_hash != item["row_hash"]:
                for campo, valor in item.items():
                    setattr(existente, campo, valor)
                gravados += 1
            else:
                ignorados += 1
        self.sessao.flush()
        return gravados, ignorados

    def upsert_fnde_repasses(self, registros: list[dict[str, Any]]) -> tuple[int, int]:
        return self._upsert_por_chave_natural(FatoFndeRepasseSeduc, registros)

    def upsert_fnde_siope(self, registros: list[dict[str, Any]]) -> tuple[int, int]:
        return self._upsert_por_chave_natural(FatoFndeSiopeSeduc, registros)

    def upsert_fnde_matriculas_fundeb(self, registros: list[dict[str, Any]]) -> tuple[int, int]:
        return self._upsert_por_chave_natural(FatoFndeMatriculaFundebSeduc, registros)


class RepositorioPipelineAuditoria:
    """Telemetria de pipelines e Dead-Letter Queue (RF12)."""

    def __init__(self, sessao: Session) -> None:
        self.sessao = sessao

    def registrar_execucao(
        self,
        *,
        batch_id: str,
        pipeline_nome: str,
        ferramenta: str,
        etapa: str,
        status: str,
        registros_lidos: int = 0,
        registros_gravados: int = 0,
        registros_duplicados_ignorados: int = 0,
        registros_erro: int = 0,
        duracao_ms: int | None = None,
        tentativa: int = 1,
        erro: str | None = None,
        detalhes: dict[str, Any] | None = None,
    ) -> PipelineExecucao:
        existente = self.sessao.scalar(
            select(PipelineExecucao).where(PipelineExecucao.batch_id == batch_id)
        )
        agora = datetime.now(UTC)
        if existente is None:
            existente = PipelineExecucao(
                batch_id=batch_id,
                pipeline_nome=pipeline_nome,
                ferramenta=ferramenta,
                etapa=etapa,
                status=status,
                registros_lidos=registros_lidos,
                registros_gravados=registros_gravados,
                registros_duplicados_ignorados=registros_duplicados_ignorados,
                registros_erro=registros_erro,
                duracao_ms=duracao_ms,
                tentativa=tentativa,
                erro=erro,
                detalhes=dict(detalhes or {}),
                finalizado_em=agora if status in ("concluida", "falha") else None,
            )
            self.sessao.add(existente)
            self.sessao.flush()
            return existente

        existente.status = status
        existente.registros_lidos = registros_lidos
        existente.registros_gravados = registros_gravados
        existente.registros_duplicados_ignorados = registros_duplicados_ignorados
        existente.registros_erro = registros_erro
        existente.duracao_ms = duracao_ms
        existente.tentativa = tentativa
        existente.erro = erro
        existente.detalhes = dict(detalhes or {})
        if status in ("concluida", "falha"):
            existente.finalizado_em = agora
        self.sessao.flush()
        return existente

    def enviar_para_dlq(
        self,
        *,
        batch_id: str,
        fonte: str,
        caminho_bruto: str,
        etapa_falha: str,
        tipo_erro: str,
        mensagem_erro: str,
        protocolo: str | None = None,
        sha256: str | None = None,
        formato: str | None = None,
    ) -> RegistroDLQ:
        registro = RegistroDLQ(
            batch_id=batch_id,
            protocolo=protocolo,
            fonte=fonte[:120],
            caminho_bruto=(caminho_bruto or "").replace("\x00", "")[:600],
            sha256=sha256,
            formato=formato,
            etapa_falha=etapa_falha[:80],
            tipo_erro=tipo_erro[:120],
            mensagem_erro=(mensagem_erro or "").replace("\x00", ""),
        )
        self.sessao.add(registro)
        self.sessao.flush()
        return registro


class RepositorioGold:
    """Operacoes idempotentes (UPSERT) para tabelas da camada analytics_gold."""

    def __init__(self, sessao: Session) -> None:
        self.sessao = sessao

    def upsert_servicos_seduc(self, servicos: list[dict[str, str]]) -> int:
        alterados = 0
        for item in servicos:
            existente = self.sessao.get(DimServicoSeduc, item["codigo"])
            if existente is None:
                self.sessao.add(DimServicoSeduc(**item))
            else:
                existente.nome = item["nome"]
                existente.descricao = item["descricao"]
                existente.publico_alvo = item["publico_alvo"]
            alterados += 1
        self.sessao.flush()
        return alterados

    def upsert_projetos_seduc(self, projetos: list[dict[str, Any]]) -> tuple[int, int]:
        """Executa UPSERT idempotente de projetos atuantes da SEDUC-MT em analytics_gold.dim_projeto_seduc."""
        gravados = 0
        ignorados = 0
        for item in projetos:
            existente = self.sessao.get(DimProjetoSeduc, item["codigo_projeto"])
            if existente is None:
                self.sessao.add(DimProjetoSeduc(**item))
                gravados += 1
            elif existente.row_hash != item["row_hash"]:
                for campo, valor in item.items():
                    setattr(existente, campo, valor)
                gravados += 1
            else:
                ignorados += 1
        self.sessao.flush()
        return gravados, ignorados

    @staticmethod
    def _iso_utc(dt: datetime | None) -> str | None:
        if dt is None:
            return None
        norm = dt.astimezone(UTC) if dt.tzinfo else dt.replace(tzinfo=UTC)
        return norm.isoformat()

    @classmethod
    def _hash_conteudo_agenda(
        cls,
        *,
        titulo: str,
        inicio_utc: datetime,
        fim_utc: datetime | None,
        local: str | None,
        descricao: str | None,
    ) -> str:
        carga = {
            "titulo": titulo,
            "inicio_utc": cls._iso_utc(inicio_utc),
            "fim_utc": cls._iso_utc(fim_utc),
            "local": local,
            "descricao": descricao,
        }
        return hashlib.sha256(json.dumps(carga, sort_keys=True).encode("utf-8")).hexdigest()

    def upsert_agenda_secretario(self, eventos: list[dict[str, Any]]) -> tuple[int, int]:
        """Retorna (inseridos_ou_atualizados, ignorados_sem_mudanca) por hash de conteudo."""
        gravados = 0
        ignorados = 0
        for ev in eventos:
            hash_novo = self._hash_conteudo_agenda(
                titulo=ev["titulo"],
                inicio_utc=ev["inicio_utc"],
                fim_utc=ev.get("fim_utc"),
                local=ev.get("local"),
                descricao=ev.get("descricao"),
            )
            existente = self.sessao.get(FatoAgendaSecretario, ev["uid"])
            if existente is None:
                self.sessao.add(FatoAgendaSecretario(**ev))
                gravados += 1
                continue

            hash_atual = self._hash_conteudo_agenda(
                titulo=existente.titulo,
                inicio_utc=existente.inicio_utc,
                fim_utc=existente.fim_utc,
                local=existente.local,
                descricao=existente.descricao,
            )
            if hash_atual != hash_novo:
                existente.titulo = ev["titulo"]
                existente.inicio_utc = ev["inicio_utc"]
                existente.fim_utc = ev.get("fim_utc")
                existente.local = ev.get("local")
                existente.descricao = ev.get("descricao")
                existente.dtstamp = ev.get("dtstamp")
                gravados += 1
            else:
                ignorados += 1
        self.sessao.flush()
        return gravados, ignorados

    def upsert_contratacoes_pncp(self, itens: list[dict[str, Any]]) -> tuple[int, int]:
        gravados = 0
        ignorados = 0
        for item in itens:
            existente = self.sessao.get(FatoContratacaoPncp, item["numero_controle_pncp"])
            if existente is None:
                self.sessao.add(FatoContratacaoPncp(**item))
                gravados += 1
            elif existente.row_hash != item["row_hash"]:
                for campo, valor in item.items():
                    setattr(existente, campo, valor)
                gravados += 1
            else:
                ignorados += 1
        self.sessao.flush()
        return gravados, ignorados

    def upsert_dres(self, dres: list[dict[str, Any]]) -> tuple[int, int]:
        gravados = 0
        ignorados = 0
        campos_comparacao = ("nome", "municipio_sede", "endereco", "telefone", "email", "fonte_codigo", "vigente")
        for item in dres:
            existente = self.sessao.get(DimDre, item["codigo_dre"])
            if existente is None:
                self.sessao.add(DimDre(**item))
                gravados += 1
            elif any(getattr(existente, c) != item.get(c) for c in campos_comparacao):
                for campo, valor in item.items():
                    setattr(existente, campo, valor)
                gravados += 1
            else:
                ignorados += 1
        self.sessao.flush()
        return gravados, ignorados

    def upsert_escolas_censo(
        self,
        escolas: list[dict[str, Any]],
        fatos: list[dict[str, Any]],
    ) -> tuple[int, int]:
        for esc in escolas:
            existente = self.sessao.get(DimEscolaMt, esc["co_entidade"])
            if existente is None:
                self.sessao.add(DimEscolaMt(**esc))
            else:
                for campo, valor in esc.items():
                    setattr(existente, campo, valor)

        gravados = 0
        ignorados = 0
        for fato in fatos:
            existente_fato = self.sessao.scalar(
                select(FatoCensoEscolarMt).where(
                    FatoCensoEscolarMt.ano_censo == fato["ano_censo"],
                    FatoCensoEscolarMt.co_entidade == fato["co_entidade"],
                )
            )
            if existente_fato is None:
                self.sessao.add(FatoCensoEscolarMt(**fato))
                gravados += 1
            elif existente_fato.row_hash != fato["row_hash"]:
                for campo, valor in fato.items():
                    setattr(existente_fato, campo, valor)
                gravados += 1
            else:
                ignorados += 1

        self.sessao.flush()
        return gravados, ignorados

    def upsert_orcamento(self, registros: list[dict[str, Any]]) -> tuple[int, int]:
        gravados = 0
        ignorados = 0
        for item in registros:
            existente = self.sessao.scalar(
                select(FatoOrcamentoSeduc).where(
                    FatoOrcamentoSeduc.chave_natural == item["chave_natural"]
                )
            )
            if existente is None:
                self.sessao.add(FatoOrcamentoSeduc(**item))
                gravados += 1
            elif existente.row_hash != item["row_hash"]:
                for campo, valor in item.items():
                    setattr(existente, campo, valor)
                gravados += 1
            else:
                ignorados += 1
        self.sessao.flush()
        return gravados, ignorados

    def upsert_metricas_solicitacoes(self, metricas: list[dict[str, Any]]) -> int:
        gravados = 0
        for item in metricas:
            existente = self.sessao.scalar(
                select(FatoSolicitacaoMetrica).where(
                    FatoSolicitacaoMetrica.data_ref == item["data_ref"],
                    FatoSolicitacaoMetrica.categoria == item["categoria"],
                    FatoSolicitacaoMetrica.situacao == item["situacao"],
                    FatoSolicitacaoMetrica.canal_origem == item["canal_origem"],
                )
            )
            if existente is None:
                self.sessao.add(FatoSolicitacaoMetrica(**item))
            else:
                for campo, valor in item.items():
                    setattr(existente, campo, valor)
            gravados += 1
        self.sessao.flush()
        return gravados

    def _upsert_por_chave_natural(
        self,
        modelo_cls: type[Any],
        registros: list[dict[str, Any]],
    ) -> tuple[int, int]:
        """Executa UPSERT idempotente em lote comparando chave_natural e row_hash."""
        dedup: dict[str, dict[str, Any]] = {}
        for item in registros:
            dedup[item["chave_natural"]] = item

        gravados = 0
        ignorados = 0
        for item in dedup.values():
            existente = self.sessao.scalar(
                select(modelo_cls).where(modelo_cls.chave_natural == item["chave_natural"])
            )
            if existente is None:
                self.sessao.add(modelo_cls(**item))
                gravados += 1
            elif existente.row_hash != item["row_hash"]:
                for campo, valor in item.items():
                    setattr(existente, campo, valor)
                gravados += 1
            else:
                ignorados += 1
        self.sessao.flush()
        return gravados, ignorados

    def upsert_fnde_repasses(self, registros: list[dict[str, Any]]) -> tuple[int, int]:
        return self._upsert_por_chave_natural(FatoFndeRepasseSeduc, registros)

    def upsert_fnde_siope(self, registros: list[dict[str, Any]]) -> tuple[int, int]:
        return self._upsert_por_chave_natural(FatoFndeSiopeSeduc, registros)

    def upsert_fnde_matriculas_fundeb(self, registros: list[dict[str, Any]]) -> tuple[int, int]:
        return self._upsert_por_chave_natural(FatoFndeMatriculaFundebSeduc, registros)
