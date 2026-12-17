"""Adaptador do portal para a recuperação vetorial/textual RF05.

Consome diretamente `PonteConsultaTextual`, `ExecutorRecuperacaoPostgreSQL` e
`ProvedorOpenAIEmbeddings` sem duplicar chunking ou embeddings. Cada consulta
abre e fecha sua própria sessão somente leitura no PostgreSQL.
"""

from __future__ import annotations

from urllib.parse import quote

from openai import OpenAI
from sqlalchemy import Engine, inspect, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from engenharia_dados.catalogo.acervo_seduc_web import FONTES_WEB_BLOQUEADAS
from engenharia_dados.recuperacao.contratos_embeddings import ProvedorEmbeddings
from engenharia_dados.recuperacao.contratos_recuperacao import (
    EstadoRecuperacao,
    EvidenciaRecuperada,
    ResultadoRecuperacao,
)
from engenharia_dados.recuperacao.executor_postgres import ExecutorRecuperacaoPostgreSQL
from engenharia_dados.recuperacao.ponte_consulta_textual import PonteConsultaTextual
from engenharia_dados.recuperacao.provedor_embeddings import ProvedorOpenAIEmbeddings

from .contratos import ConsultaDocumental, Evidencia, RecuperadorDocumental
from .fontes_banco import revisar_texto_fonte

_MAX_EVIDENCIAS = 8
_TABELA_PROVENIENCIA_RF05 = "documentos_chunks_spans_trechos"
_SCHEMA_ACERVO = "acervo_estruturado"


def _formatar_titulo(evidencia: EvidenciaRecuperada) -> str:
    titulo = evidencia.titulo_fonte.strip() if evidencia.titulo_fonte else "Documento oficial"
    if evidencia.codigo_documento:
        titulo = revisar_texto_fonte(evidencia.codigo_documento, "titulo", titulo)
    if evidencia.secao and evidencia.secao.strip():
        titulo = f"{titulo} — {evidencia.secao.strip()}"
    return titulo[:300]


def _formatar_id(evidencia: EvidenciaRecuperada) -> str:
    prefixo = evidencia.codigo_documento.strip() if evidencia.codigo_documento else "chunk"
    return f"{prefixo}:chunk:{evidencia.chunk_id}"[:200]


def _formatar_url(evidencia: EvidenciaRecuperada) -> str:
    if not evidencia.codigo_documento or not evidencia.codigo_documento.strip():
        return ""
    return f"/api/acervo/{quote(evidencia.codigo_documento.strip(), safe='')}/documento"


def adaptar_resultado_rf05(
    resultado: ResultadoRecuperacao,
    *,
    servico: str | None = None,
) -> ConsultaDocumental:
    """Converte `ResultadoRecuperacao` (RF05) para o contrato `ConsultaDocumental`.

    Somente `EstadoRecuperacao.EVIDENCIA` sem pendência de revisão gera evidências
    públicas. `candidatas_revisao` nunca são expostas como evidência factual.
    """
    if resultado.estado is EstadoRecuperacao.AUSENCIA:
        return ConsultaDocumental(estado="ausente")
    if (
        resultado.estado is not EstadoRecuperacao.EVIDENCIA
        or resultado.revisao_necessaria
        or resultado.candidatas_revisao
    ):
        return ConsultaDocumental(estado="revisao_necessaria")

    servico_limpo = servico.strip() if servico else ""
    selecionadas: list[Evidencia] = []
    for item in resultado.evidencias:
        if item.codigo_documento in FONTES_WEB_BLOQUEADAS:
            continue
        if servico_limpo:
            if not item.servicos_relacionados or servico_limpo not in item.servicos_relacionados:
                continue
        selecionadas.append(
            Evidencia(
                id=_formatar_id(item),
                title=_formatar_titulo(item),
                content=item.conteudo[:8000],
                url=_formatar_url(item),
            )
        )
        if len(selecionadas) >= _MAX_EVIDENCIAS:
            break

    if not selecionadas:
        return ConsultaDocumental(estado="ausente")
    return ConsultaDocumental(estado="evidencia", evidencias=selecionadas)


class AdaptadorRecuperacaoRF05:
    """Implementa `RecuperadorDocumental` sobre a recuperação vetorial RF05.

    Requer PostgreSQL com o esquema de proveniência RF05 e provedor de embeddings.
    Quando o banco é PostgreSQL mas as tabelas RF05 ou a chave OpenAI ainda não
    estão disponíveis, pode delegar ao recuperador textual PostgreSQL+Silo.
    Nunca utiliza fallback local em SQLite ou arquivos estáticos.
    """

    def __init__(
        self,
        engine: Engine,
        *,
        modelo_codigo: str,
        dimensoes: int,
        openai_api_key: str = "",
        timeout: float = 25.0,
        limite: int = _MAX_EVIDENCIAS,
        provedor_embeddings: ProvedorEmbeddings | None = None,
        fallback_textual: RecuperadorDocumental | None = None,
    ) -> None:
        self.engine = engine
        self.modelo_codigo = modelo_codigo
        self.dimensoes = dimensoes
        self._openai_api_key = openai_api_key.strip()
        self._timeout = timeout
        self._limite = max(1, min(limite, _MAX_EVIDENCIAS))
        self._provedor_embeddings = provedor_embeddings
        self._fallback_textual = fallback_textual

    def _buscar_acervo_vetorial_publico(
        self,
        sessao: Session,
        consulta: str,
        servico: str | None,
    ) -> ConsultaDocumental | None:
        """Aplica os filtros de fonte antes de ordenar e limitar a busca legada."""
        if not self._openai_api_key:
            return None
        row_modelo = sessao.execute(
            text(
                "SELECT codigo, dimensoes FROM public.modelos_embedding "
                "ORDER BY criado_em DESC LIMIT 1"
            )
        ).first()
        if row_modelo is None:
            return None
        modelo_cod, dims = str(row_modelo[0]), int(row_modelo[1])
        modelo_openai = (
            "text-embedding-3-large"
            if "large" in modelo_cod
            else "text-embedding-3-small"
        )
        cliente = OpenAI(api_key=self._openai_api_key, timeout=self._timeout, max_retries=0)
        try:
            emb = cliente.embeddings.create(
                model=modelo_openai,
                input=consulta,
                dimensions=dims,
            ).data[0].embedding
        finally:
            cliente.close()
        vetor_sql = "[" + ",".join(f"{x:.8f}" for x in emb) + "]"
        rows = sessao.execute(
            text(
                """
                SELECT t.id, t.conteudo, t.identificador, t.titulo
                FROM public.acervo_embeddings e
                JOIN public.vw_acervo_recuperavel t ON t.id = e.trecho_id
                JOIN catalogo_local.fontes_acervo f ON f.id = t.fonte_id
                JOIN acervo_estruturado.documentos_versoes v ON v.id = t.versao_documento_id
                WHERE e.modelo_codigo = :modelo AND e.dimensoes = :dimensoes
                  AND f.status_vigencia = 'vigente' AND v.pii_detectado = false
                  AND f.autorizado IS TRUE AND v.vigente IS TRUE AND v.nao_confiavel IS FALSE
                  AND f.codigo_documento <> ALL(CAST(:fontes_bloqueadas AS text[]))
                  AND (:servico = '' OR CAST(f.servicos_relacionados AS jsonb) ? :servico)
                ORDER BY e.embedding OPERATOR(public.<=>) CAST(:vetor AS public.vector), t.id
                LIMIT :limite
                """
            ),
            {"modelo": modelo_cod, "dimensoes": dims, "vetor": vetor_sql, "limite": self._limite,
             "servico": servico or "", "fontes_bloqueadas": sorted(FONTES_WEB_BLOQUEADAS)},
        ).all()
        if not rows:
            return ConsultaDocumental(estado="ausente")
        evidencias = [
            Evidencia(
                id=f"{r[2]}:trecho:{r[0]}"[:200],
                title=revisar_texto_fonte(str(r[2]), "titulo", r[3] or "Documento oficial")[:300],
                content=(r[1] or "")[:1500],
                url=f"/api/acervo/{quote(str(r[2]), safe='')}/documento",
            )
            for r in rows
            if (r[1] or "").strip()
        ]
        if not evidencias:
            return ConsultaDocumental(estado="ausente")
        return ConsultaDocumental(estado="evidencia", evidencias=evidencias)

    def _delegar_textual_ou_indisponivel(
        self, pergunta: str, servico: str | None
    ) -> ConsultaDocumental:
        if self._fallback_textual is not None:
            return self._fallback_textual.buscar(pergunta, servico)
        return ConsultaDocumental(estado="indisponivel")

    def buscar(self, pergunta: str, servico: str | None = None) -> ConsultaDocumental:
        if self.engine.dialect.name != "postgresql":
            return ConsultaDocumental(estado="indisponivel")

        from engenharia_dados.extracao.pii import mascarar_pii

        consulta = mascarar_pii(pergunta.strip()[:2000]).texto_mascarado
        if not consulta:
            return ConsultaDocumental(estado="ausente")

        if self._provedor_embeddings is None and not self._openai_api_key:
            return self._delegar_textual_ou_indisponivel(consulta, servico)

        cliente_criado: OpenAI | None = None
        try:
            with Session(self.engine) as sessao:
                sessao.execute(text("SET TRANSACTION READ ONLY"))
                sessao.execute(text("SET LOCAL statement_timeout = '10s'"))
                conexao = sessao.connection()
                if not inspect(conexao).has_table(_TABELA_PROVENIENCIA_RF05, schema=_SCHEMA_ACERVO):
                    vetorial = self._buscar_acervo_vetorial_publico(sessao, consulta, servico)
                    if vetorial is not None:
                        return vetorial
                    return self._delegar_textual_ou_indisponivel(consulta, servico)

                if self._provedor_embeddings is not None:
                    provedor = self._provedor_embeddings
                else:
                    cliente_criado = OpenAI(
                        api_key=self._openai_api_key,
                        timeout=self._timeout,
                        max_retries=0,
                    )
                    provedor = ProvedorOpenAIEmbeddings(cliente=cliente_criado)

                ponte = PonteConsultaTextual(
                    provedor=provedor,
                    executor=ExecutorRecuperacaoPostgreSQL(sessao),
                    modelo_codigo=self.modelo_codigo,
                    dimensoes=self.dimensoes,
                )
                resultado = ponte.executar(consulta, limite=self._limite)
                return adaptar_resultado_rf05(resultado, servico=servico)
        except (SQLAlchemyError, RuntimeError, ValueError):
            return ConsultaDocumental(estado="indisponivel")
        except Exception:
            return ConsultaDocumental(estado="indisponivel")
        finally:
            if cliente_criado is not None:
                cliente_criado.close()
