"""Fontes do agente: catálogo SQL e trechos elegíveis com original no Silo.

Não carrega arquivos locais nem recria chunks/embeddings. A recuperação textual
pode ser substituída pelo adaptador RF05 quando a entrega da dev for integrada.
"""

import re
import unicodedata
from urllib.parse import quote, urlsplit

from sqlalchemy import Engine, inspect, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from engenharia_dados.storage.silo_cliente import ProtocoloStorage
from backend.banco.metadados import tabela_existe
from .contratos import ConsultaDocumental, Evidencia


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
    return [dict(row) for row in rows]


def catalogo_do_banco(sessao: Session, termo: str) -> list[Evidencia]:
    rows = servicos_do_banco(sessao)
    tokens = set(re.findall(r'\w+', _normalizar(termo)))
    generico = not tokens or bool(tokens & {'todos', 'listar', 'servicos'})
    encontrados = []
    for row in rows:
        searchable = set(re.findall(r'\w+', _normalizar(f"{row['codigo']} {row['nome']} {row['descricao']}")))
        score = len(tokens & searchable)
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
                    WHERE v.vigente = true
                      AND v.pii_detectado = false AND f.autorizado = true
                      AND f.status_vigencia = 'vigente'
                      AND (:servico = '' OR CAST(f.servicos_relacionados AS jsonb) ? :servico)
                      AND to_tsvector('portuguese', t.conteudo) @@ plainto_tsquery('portuguese', :pergunta)
                    ORDER BY ts_rank_cd(to_tsvector('portuguese', t.conteudo),
                                        plainto_tsquery('portuguese', :pergunta)) DESC, t.id
                    LIMIT 5
                """), {'pergunta': pergunta[:2000], 'servico': servico or ''}).mappings().all()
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
                title=str(row['titulo']), content=str(row['conteudo'])[:8000],
                url=f"/api/acervo/{quote(row['identificador'], safe='')}/documento"))
        return ConsultaDocumental(estado='evidencia', evidencias=evidencias)
