"""Executor PostgreSQL da busca vetorial com proveniência RF05."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Mapping
from typing import Any

from sqlalchemy import bindparam, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from .consulta_vetorial import SolicitacaoConsultaVetorial
from .contratos_recuperacao import (
    CandidataRevisao,
    CitacaoRecuperada,
    EstadoRecuperacao,
    EvidenciaRecuperada,
    MotivoRevisao,
    ResultadoRecuperacao,
)
from .politica_elegibilidade import SnapshotElegibilidade, avaliar_elegibilidade

_BUSCA = text(
    """
    SELECT trecho_id, conteudo, identificador, titulo, url_origem, distancia
    FROM public.buscar_acervo_vetorial(
        :modelo_codigo, CAST(:vetor AS public.vector), :limite
    )
    """
)
_PROVENIENCIA = text(
    """
    SELECT a.trecho_id, t.conteudo AS trecho_conteudo,
           s.id AS span_id, s.documento_chunk_id, s.versao_documento_id,
           s.ordem_span, s.elemento_id, s.element_anchor, s.localizacao,
           s.offset_original_inicio, s.offset_original_fim,
           s.offset_normalizado_inicio, s.offset_normalizado_fim,
           c.id AS chunk_pk, c.chunk_id, c.chunk_fingerprint,
           c.conteudo_indexavel, c.ordem_apresentacao, c.secao, c.metadados,
           g.id AS geracao_pk, g.generation_id, g.estado AS estado_geracao,
           v.id AS versao_id, v.sha256 AS sha256_documento,
           v.vigente, v.nao_confiavel,
           f.codigo_documento, f.titulo AS titulo_fonte,
           f.autorizado, to_jsonb(f)->'servicos_relacionados' AS servicos_relacionados,
           to_jsonb(f)->>'status_vigencia' AS status_vigencia,
           t.elemento_id AS trecho_elemento_id, e.versao_documento_id AS elemento_versao,
           c.versao_documento_id AS chunk_versao, g.versao_documento_id AS geracao_versao,
           (f.vigencia_inicio IS NULL OR f.vigencia_inicio <= CURRENT_DATE)
           AND (f.vigencia_fim IS NULL OR f.vigencia_fim >= CURRENT_DATE)
           AS fonte_vigente,
           e.id AS elemento_pk
    FROM acervo_estruturado.documentos_chunks_spans_trechos a
    JOIN public.acervo_trechos t ON t.id = a.trecho_id
    LEFT JOIN acervo_estruturado.documentos_chunks_spans s
      ON s.id = a.documento_chunk_span_id
    LEFT JOIN acervo_estruturado.documentos_chunks c ON c.id = s.documento_chunk_id
    LEFT JOIN acervo_estruturado.documentos_geracoes_chunking g
      ON g.id = c.geracao_id
    LEFT JOIN acervo_estruturado.documentos_versoes v
      ON v.id = c.versao_documento_id
    LEFT JOIN catalogo_local.fontes_acervo f ON f.id = v.fonte_id
    LEFT JOIN acervo_estruturado.documentos_elementos e ON e.id = s.elemento_id
    WHERE a.trecho_id IN :trecho_ids
    """).bindparams(bindparam("trecho_ids", expanding=True))
_SPANS = text(
    """
    SELECT s.documento_chunk_id, s.versao_documento_id, s.ordem_span,
           s.elemento_id, s.element_anchor, s.localizacao,
           s.offset_original_inicio, s.offset_original_fim,
           s.offset_normalizado_inicio, s.offset_normalizado_fim,
           c.chunk_id
    FROM acervo_estruturado.documentos_chunks_spans s
    JOIN acervo_estruturado.documentos_chunks c ON c.id = s.documento_chunk_id
    JOIN acervo_estruturado.documentos_elementos e
      ON e.id = s.elemento_id AND e.versao_documento_id = s.versao_documento_id
    WHERE s.documento_chunk_id IN :chunk_ids
    ORDER BY s.documento_chunk_id, s.ordem_span
    """
).bindparams(bindparam("chunk_ids", expanding=True))


def _combinar_vigencia(versao: bool | None, fonte: bool | None) -> bool | None:
    """Preserva ausência e contradição entre os indicadores disponíveis."""
    if versao is None or fonte is None or versao != fonte:
        return None
    return versao


class ExecutorRecuperacaoPostgreSQL:
    """Executa a função vetorial e promove somente proveniências completas."""

    def __init__(self, sessao: Session) -> None:
        if not isinstance(sessao, Session):
            raise TypeError("sessao deve ser Session")
        self._sessao = sessao

    def executar(self, solicitacao: SolicitacaoConsultaVetorial) -> ResultadoRecuperacao:
        try:
            return self._executar(solicitacao)
        except SQLAlchemyError:
            raise RuntimeError("serviço de recuperação indisponível") from None

    def _executar(self, solicitacao: SolicitacaoConsultaVetorial) -> ResultadoRecuperacao:
        if not isinstance(solicitacao, SolicitacaoConsultaVetorial):
            raise TypeError("solicitacao deve ser SolicitacaoConsultaVetorial")
        vetor = "[" + ",".join(str(float(valor)) for valor in solicitacao.vetor) + "]"
        with self._sessao.no_autoflush:
            linhas = self._sessao.execute(
                _BUSCA,
                {
                    "modelo_codigo": solicitacao.modelo_codigo,
                    "vetor": vetor,
                    "limite": solicitacao.limite,
                },
            ).mappings().all()
            if not linhas:
                return ResultadoRecuperacao(
                    EstadoRecuperacao.AUSENCIA,
                    revisao_necessaria=True,
                    motivo="consulta vetorial sem resultados",
                )
            ids = [int(linha["trecho_id"]) for linha in linhas]
            proveniencias = self._sessao.execute(
                _PROVENIENCIA, {"trecho_ids": ids}
            ).mappings().all()
            por_trecho = defaultdict(list)
            for linha in proveniencias:
                por_trecho[int(linha["trecho_id"])].append(linha)
            if any(trecho_id not in por_trecho for trecho_id in ids):
                return self._inconfiavel("resultado vetorial sem proveniência completa")
            for item in proveniencias:
                if (item["span_id"] is None or item["chunk_pk"] is None
                    or item["geracao_pk"] is None or item["versao_id"] is None
                    or item["elemento_pk"] is None
                    or item["trecho_elemento_id"] != item["elemento_id"]
                    or item["elemento_versao"] != item["versao_documento_id"]
                    or item["chunk_versao"] != item["versao_documento_id"]
                    or item["geracao_versao"] != item["versao_documento_id"]):
                    return self._conflito("associação de proveniência inconsistente")

            chunk_ids = list({int(linha["chunk_pk"]) for linha in proveniencias})
            linhas_spans = self._sessao.execute(
                _SPANS, {"chunk_ids": chunk_ids}
            ).mappings().all()
            spans_por_chunk = defaultdict(list)
            for linha in linhas_spans:
                spans_por_chunk[int(linha["documento_chunk_id"])].append(linha)

            evidencias: list[EvidenciaRecuperada] = []
            candidatas: list[CandidataRevisao] = []
            vistos: set[str] = set()
            for linha_vetor in linhas:
                trecho_id = int(linha_vetor["trecho_id"])
                candidatos = por_trecho[trecho_id]
                chunks = {int(item["chunk_pk"]) for item in candidatos}
                if len(chunks) != 1:
                    return self._conflito("trecho associado a chunks divergentes")
                linha = candidatos[0]
                if linha["trecho_conteudo"] != linha_vetor["conteudo"]:
                    return self._conflito("conteúdo do trecho diverge do resultado vetorial")
                if linha["chunk_id"] in vistos:
                    continue
                vistos.add(linha["chunk_id"])
                status = linha["status_vigencia"]
                if status is not None and status != "vigente":
                    return self._inconfiavel("status de vigência não vigente ou indeterminado")
                servicos = linha["servicos_relacionados"]
                if servicos is not None and (not isinstance(servicos, list) or any(
                    not isinstance(s, str) or not s.strip() for s in servicos
                )):
                    return self._inconfiavel("metadados de serviços inválidos")
                vigencia = _combinar_vigencia(linha["vigente"], linha["fonte_vigente"])
                snapshot = SnapshotElegibilidade(
                    autorizado=linha["autorizado"],
                    vigente=True if vigencia is None else vigencia,
                    nao_confiavel=linha["nao_confiavel"],
                    estado_geracao=linha["estado_geracao"],
                    tecnicamente_indexavel=bool(linha["conteudo_indexavel"].strip()),
                    versao_documento_id=linha["versao_id"],
                    geracao_id=linha["geracao_pk"],
                    generation_id=linha["generation_id"],
                    chunk_id=linha["chunk_id"],
                    chunk_fingerprint=linha["chunk_fingerprint"],
                    chunk_geracao_id=linha["geracao_pk"],
                    chunk_versao_documento_id=linha["versao_documento_id"],
                    chunk_generation_id=linha["generation_id"],
                )
                decisao = avaliar_elegibilidade(snapshot)
                if not decisao.elegivel:
                    return self._inconfiavel(decisao.motivo.value)
                citacoes = tuple(self._citacao(item) for item in spans_por_chunk[linha["chunk_pk"]])
                if not citacoes:
                    return self._inconfiavel("chunk sem spans de origem")
                if vigencia is None:
                    candidatas.append(CandidataRevisao(
                        versao_documento_id=linha["versao_documento_id"],
                        chunk_id=linha["chunk_id"],
                        generation_id=linha["generation_id"],
                        conteudo=linha["conteudo_indexavel"],
                        citacoes=citacoes,
                        motivo=MotivoRevisao.VIGENCIA_INDETERMINADA,
                    ))
                    continue
                metadados = dict(linha["metadados"] or {})
                metadados["recuperacao"] = {
                    "trecho_id": trecho_id,
                    "distancia": float(linha_vetor["distancia"]),
                }
                evidencias.append(
                    EvidenciaRecuperada(
                        versao_documento_id=linha["versao_documento_id"],
                        chunk_id=linha["chunk_id"],
                        chunk_fingerprint=linha["chunk_fingerprint"],
                        generation_id=linha["generation_id"],
                        conteudo=linha["conteudo_indexavel"],
                        ordem=linha["ordem_apresentacao"],
                        citacoes=citacoes,
                        codigo_documento=linha["codigo_documento"],
                        titulo_fonte=linha["titulo_fonte"],
                        sha256_documento=linha["sha256_documento"],
                        secao=linha["secao"],
                        metadados=metadados,
                        servicos_relacionados=None if servicos is None else tuple(servicos),
                        fonte_autorizada=True,
                        fonte_vigente=True,
                        fonte_confiavel=True,
                    )
                )
            citacoes = tuple(c for evidencia in evidencias for c in evidencia.citacoes)
            if candidatas:
                return ResultadoRecuperacao(
                    EstadoRecuperacao.REVISAO_NECESSARIA,
                    evidencias=tuple(evidencias),
                    citacoes=citacoes,
                    revisao_necessaria=True,
                    motivo="vigência indeterminada",
                    candidatas_revisao=tuple(candidatas),
                )
            return ResultadoRecuperacao(EstadoRecuperacao.EVIDENCIA, tuple(evidencias), citacoes)

    @staticmethod
    def _citacao(linha: Mapping[str, Any]) -> CitacaoRecuperada:
        return CitacaoRecuperada(
            versao_documento_id=linha["versao_documento_id"],
            chunk_id=linha["chunk_id"],
            elemento_id=linha["elemento_id"],
            element_anchor=linha["element_anchor"],
            ordem_span=linha["ordem_span"],
            localizacao=linha["localizacao"],
            offset_original_inicio=linha["offset_original_inicio"],
            offset_original_fim=linha["offset_original_fim"],
            offset_normalizado_inicio=linha["offset_normalizado_inicio"],
            offset_normalizado_fim=linha["offset_normalizado_fim"],
        )

    @staticmethod
    def _inconfiavel(motivo: str) -> ResultadoRecuperacao:
        return ResultadoRecuperacao(
            EstadoRecuperacao.NAO_CONFIAVEL,
            revisao_necessaria=True,
            motivo=motivo,
        )

    @staticmethod
    def _conflito(motivo: str) -> ResultadoRecuperacao:
        return ResultadoRecuperacao(
            EstadoRecuperacao.CONFLITO,
            revisao_necessaria=True,
            motivo=motivo,
        )
