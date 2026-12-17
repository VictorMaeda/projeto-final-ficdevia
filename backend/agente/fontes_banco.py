"""Fontes do agente: catálogo SQL e recuperação textual PostgreSQL+Silo."""

import re
import unicodedata
from urllib.parse import quote, urlsplit

from sqlalchemy import Engine, inspect, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from engenharia_dados.catalogo.acervo_seduc_web import CATALOGO_ACERVO_WEB_SEDUC, FONTES_WEB_BLOQUEADAS
from engenharia_dados.storage.silo_cliente import ProtocoloStorage
from backend.banco.metadados import tabela_existe
from backend.domain import revisar_texto_catalogado
from backend.dominio.seduc.servicos import (
    CATALOGO_SERVICOS_SEDUC,
    SINONIMOS_SERVICOS_SEDUC,
    identificar_servicos_por_texto,
    termos_busca_textual_or,
    texto_normalizado_corrigido,
)
from .contratos import ConsultaDocumental, Evidencia

_SERVICOS_POR_CODIGO = {item["codigo"]: item for item in CATALOGO_SERVICOS_SEDUC}
_FONTES_WEB_POR_CODIGO = {item["codigo"]: item for item in CATALOGO_ACERVO_WEB_SEDUC}

def _normalizar(value: str) -> str:
    return ''.join(c for c in unicodedata.normalize('NFKD', value.lower()) if not unicodedata.combining(c))


def servicos_do_banco(sessao: Session) -> list[dict]:
    # A tradução de schemas é utilizada somente pelos testes SQLite da camada de dados.
    bind = sessao.get_bind()
    schema = bind.get_execution_options().get('schema_translate_map', {}).get('analytics_gold', 'analytics_gold')
    if not tabela_existe(sessao, 'analytics_gold', 'dim_servico_seduc'):
        return []
    table = 'analytics_gold.dim_servico_seduc' if schema else 'dim_servico_seduc'
    rows = sessao.execute(text(f'SELECT codigo, nome, descricao, publico_alvo FROM {table} ORDER BY codigo LIMIT 50')).mappings().all()
    catalogo = []
    for row in rows:
        item = dict(row)
        referencia = _SERVICOS_POR_CODIGO.get(item["codigo"], {})
        for campo in ("nome", "descricao", "publico_alvo"):
            if item[campo] and campo in referencia:
                item[campo] = revisar_texto_catalogado(item[campo], referencia[campo])
        catalogo.append(item)
    return catalogo


def revisar_texto_fonte(codigo: str, campo: str, texto: str) -> str:
    referencia = _FONTES_WEB_POR_CODIGO.get(codigo, {}).get(campo)
    return revisar_texto_catalogado(texto, referencia) if referencia else texto


STOPWORDS_CATALOGO = frozenset({
    'a', 'ao', 'aos', 'as', 'com', 'como', 'da', 'das', 'de', 'do', 'dos', 'e', 'em',
    'esta', 'este', 'fazer', 'isso', 'me', 'meu', 'minha', 'na', 'nas', 'no', 'nos',
    'o', 'onde', 'os', 'ou', 'para', 'por', 'porque', 'posso', 'preciso', 'qual',
    'quais', 'quando', 'que', 'quero', 'se', 'ser', 'seu', 'sobre', 'sua', 'te', 'tem',
    'ter', 'um', 'uma', 'umas', 'uns',
})
TERMOS_GENERICOS_CATALOGO = frozenset({'todos', 'listar', 'servicos', 'catalogo', 'seduc'})


def _tokens_relevantes(texto: str) -> set[str]:
    return {
        token
        for token in re.findall(r'\w+', _normalizar(texto))
        if len(token) >= 3 and token not in STOPWORDS_CATALOGO
    }


def catalogo_do_banco(sessao: Session, termo: str) -> list[Evidencia]:
    rows = servicos_do_banco(sessao)
    if not rows:
        return []
    termo_limpo = termo.strip()
    termo_corrigido = texto_normalizado_corrigido(termo_limpo)
    tokens_brutos = set(re.findall(r'\w+', termo_corrigido))
    tokens = _tokens_relevantes(termo_corrigido)
    generico = not termo_limpo or bool(tokens_brutos & TERMOS_GENERICOS_CATALOGO)
    if not tokens and not generico:
        return []
    bonus_sinonimos = dict(identificar_servicos_por_texto(termo_limpo))
    encontrados = []
    for row in rows:
        sinonimos_row = " ".join(SINONIMOS_SERVICOS_SEDUC.get(row['codigo'], ()))
        searchable = _tokens_relevantes(f"{row['codigo']} {row['nome']} {row['descricao']} {sinonimos_row}")
        score = len(tokens & searchable) * 2 + bonus_sinonimos.get(row['codigo'], 0)
        if score or generico:
            encontrados.append((score, Evidencia(id=f"SERVICO-{row['codigo']}",
                title=f"Serviço cadastrado: {row['nome']}",
                content=f"{row['nome']}\n{row['descricao']}\nPúblico: {row['publico_alvo']}", url='#/servicos')))
    return [item for _, item in sorted(encontrados, key=lambda pair: -pair[0])[:5]]


class RecuperadorPostgresSilo:
    def __init__(self, engine: Engine, storage: ProtocoloStorage, buckets: tuple[str, ...]):
        self.engine, self.storage, self.buckets = engine, storage, set(buckets)

    def buscar(self, pergunta: str, servico: str | None = None) -> ConsultaDocumental:
        if self.engine.dialect.name != 'postgresql':
            return ConsultaDocumental(estado='indisponivel')
        try:
            with self.engine.begin() as connection:
                connection.execute(text('SET TRANSACTION READ ONLY'))
                connection.execute(text("SET LOCAL statement_timeout = '10s'"))
                if not inspect(connection).has_table('vw_acervo_recuperavel', schema='public'):
                    return ConsultaDocumental(estado='indisponivel')
                rows = connection.execute(text("""
                    SELECT t.id, t.identificador, t.titulo, t.conteudo,
                           t.versao_documento, v.caminho_silo, v.sha256, v.tamanho_bytes
                    FROM public.vw_acervo_recuperavel t
                    JOIN acervo_estruturado.documentos_versoes v ON v.id = t.versao_documento_id
                    JOIN catalogo_local.fontes_acervo f ON f.id = t.fonte_id
                    WHERE v.vigente = true AND v.nao_confiavel IS FALSE
                      AND v.pii_detectado = false AND f.autorizado = true
                      AND f.status_vigencia = 'vigente'
                      AND f.codigo_documento <> ALL(CAST(:fontes_bloqueadas AS text[]))
                      AND (:servico = '' OR CAST(f.servicos_relacionados AS jsonb) ? :servico)
                      AND to_tsvector('portuguese', t.conteudo) @@ plainto_tsquery('portuguese', :pergunta)
                    ORDER BY ts_rank_cd(to_tsvector('portuguese', t.conteudo),
                                        plainto_tsquery('portuguese', :pergunta)) DESC, t.id
                    LIMIT 5
                """), {'pergunta': pergunta[:2000], 'servico': servico or '',
                       'fontes_bloqueadas': sorted(FONTES_WEB_BLOQUEADAS)}).mappings().all()
                if not rows:
                    consulta_or = termos_busca_textual_or(pergunta)
                    if consulta_or:
                        rows = connection.execute(text("""
                            SELECT t.id, t.identificador, t.titulo, t.conteudo,
                                   t.versao_documento, v.caminho_silo, v.sha256, v.tamanho_bytes
                            FROM public.vw_acervo_recuperavel t
                            JOIN acervo_estruturado.documentos_versoes v ON v.id = t.versao_documento_id
                            JOIN catalogo_local.fontes_acervo f ON f.id = t.fonte_id
                            WHERE v.vigente = true AND v.nao_confiavel IS FALSE
                              AND v.pii_detectado = false AND f.autorizado = true
                              AND f.status_vigencia = 'vigente'
                              AND f.codigo_documento <> ALL(CAST(:fontes_bloqueadas AS text[]))
                              AND (:servico = '' OR CAST(f.servicos_relacionados AS jsonb) ? :servico)
                              AND to_tsvector('portuguese', t.conteudo) @@ websearch_to_tsquery('portuguese', :consulta_or)
                            ORDER BY ts_rank_cd(to_tsvector('portuguese', t.conteudo),
                                                websearch_to_tsquery('portuguese', :consulta_or)) DESC, t.id
                            LIMIT 5
                        """), {'consulta_or': consulta_or[:2000], 'servico': servico or '',
                               'fontes_bloqueadas': sorted(FONTES_WEB_BLOQUEADAS)}).mappings().all()
        except SQLAlchemyError:
            return ConsultaDocumental(estado='indisponivel')
        if not rows:
            return ConsultaDocumental(estado='ausente')
        evidencias = []
        objetos = {}
        for row in rows:
            uri = urlsplit(row['caminho_silo'])
            if uri.scheme not in {'s3', 's3a'} or uri.netloc not in self.buckets or not uri.path.lstrip('/'):
                return ConsultaDocumental(estado='revisao_necessaria')
            identity = (row['caminho_silo'], row['sha256'], row['tamanho_bytes'])
            try:
                if identity not in objetos:
                    objetos[identity] = self.storage.validar_objeto(uri.netloc, uri.path.lstrip('/'),
                        sha256=row['sha256'], tamanho_bytes=row['tamanho_bytes'])
            except Exception:
                return ConsultaDocumental(estado='indisponivel')
            if not objetos[identity]:
                return ConsultaDocumental(estado='revisao_necessaria')
            evidencias.append(Evidencia(id=f"{row['identificador']}:trecho:{row['id']}:v{row['versao_documento']}",
                title=revisar_texto_fonte(row['identificador'], 'titulo', str(row['titulo'])),
                content=str(row['conteudo'])[:8000],
                url=f"/api/acervo/{quote(row['identificador'], safe='')}/documento"))
        return ConsultaDocumental(estado='evidencia', evidencias=evidencias)
