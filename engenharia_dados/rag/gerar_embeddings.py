# Pipeline versionavel e idempotente de segmentacao (acervo_trechos) e embeddings OpenAI (acervo_embeddings)
from __future__ import annotations

import argparse
from dataclasses import dataclass
import hashlib
import html
import json
import os
import re
import time
from typing import Any
from uuid import uuid4

from dotenv import load_dotenv
from openai import OpenAI
import psycopg

MODELO_OPENAI = "text-embedding-3-large"
DIMENSOES_PADRAO = 1536
MODELO_CODIGO_PADRAO = f"{MODELO_OPENAI}-{DIMENSOES_PADRAO}"
VERSAO_SEGMENTACAO_PADRAO = "v1-1200c-200o"

_RE_TAGS = re.compile(r"<[^>]+>")
_RE_ESPACOS = re.compile(r"[ \t]+")
_RE_QUEBRAS = re.compile(r"\n{3,}")


@dataclass(frozen=True)
class ResumoEmbeddings:
    batch_id: str
    modelo_codigo: str
    dimensoes: int
    versao_segmentacao: str
    elementos_lidos: int
    trechos_criados: int
    embeddings_gerados: int
    duracao_ms: int


def _limpar_html_e_espacos(texto: str) -> str:
    sem_tags = _RE_TAGS.sub(" ", html.unescape(texto))
    linhas = [_RE_ESPACOS.sub(" ", ln).strip() for ln in sem_tags.splitlines()]
    unido = "\n".join(ln for ln in linhas if ln)
    return _RE_QUEBRAS.sub("\n\n", unido).strip()


def normalizar_conteudo_elemento(conteudo_texto: str, formato: str) -> str:
    """Extrai texto semantico limpo, evitando ruido gigante de JSONs SPA (ex.: departmentSections)."""
    bruto = (conteudo_texto or "").strip()
    if not bruto:
        return ""

    if formato == "json" or (bruto.startswith("{") and '"departmentSections"' in bruto):
        try:
            obj = json.loads(bruto)
            if isinstance(obj, dict) and ("steps" in obj or "info" in obj or "description" in obj):
                partes: list[str] = []
                if obj.get("title"):
                    partes.append(f"Serviço: {_limpar_html_e_espacos(str(obj['title']))}")
                if obj.get("description"):
                    partes.append(f"Descrição: {_limpar_html_e_espacos(str(obj['description']))}")
                dept = obj.get("department")
                if isinstance(dept, dict) and dept.get("name"):
                    partes.append(f"Órgão: {_limpar_html_e_espacos(str(dept['name']))}")
                for item in obj.get("info") or []:
                    if isinstance(item, dict):
                        t = _limpar_html_e_espacos(str(item.get("title") or ""))
                        d = _limpar_html_e_espacos(str(item.get("description") or ""))
                        if t or d:
                            partes.append(f"{t}: {d}".strip(": "))
                for idx_s, step in enumerate(obj.get("steps") or [], start=1):
                    if isinstance(step, dict):
                        t = _limpar_html_e_espacos(str(step.get("title") or ""))
                        d = _limpar_html_e_espacos(str(step.get("description") or ""))
                        if t or d:
                            partes.append(f"Etapa {idx_s} - {t}: {d}".strip(": "))
                consolidado = "\n\n".join(p for p in partes if p)
                if consolidado:
                    return consolidado
        except Exception:
            pass

    return _limpar_html_e_espacos(bruto)


def segmentar_texto(
    texto: str,
    *,
    max_chars: int = 1200,
    overlap_chars: int = 200,
) -> list[str]:
    """Divide texto em trechos coerentes respeitando fronteiras de paragrafo e frase."""
    limpo = texto.strip()
    if not limpo:
        return []
    if len(limpo) <= max_chars:
        return [limpo]

    chunks: list[str] = []
    inicio = 0
    total = len(limpo)

    while inicio < total:
        fim = min(inicio + max_chars, total)
        if fim < total:
            corte_par = limpo.rfind("\n\n", inicio + int(max_chars * 0.45), fim)
            corte_frase = limpo.rfind(". ", inicio + int(max_chars * 0.45), fim)
            corte_esp = limpo.rfind(" ", inicio + int(max_chars * 0.5), fim)
            if corte_par != -1:
                fim = corte_par + 2
            elif corte_frase != -1:
                fim = corte_frase + 1
            elif corte_esp != -1:
                fim = corte_esp

        bloco = limpo[inicio:fim].strip()
        if bloco:
            chunks.append(bloco)
        if fim >= total:
            break
        proximo = max(fim - overlap_chars, inicio + 1)
        inicio = proximo

    return chunks


def _normalizar_url_psycopg(url_banco: str) -> str:
    return url_banco.replace("postgresql+psycopg://", "postgresql://").replace(
        "postgresql+psycopg2://", "postgresql://"
    )


def gerar_trechos_e_embeddings(
    database_url: str,
    openai_api_key: str,
    *,
    modelo_openai: str = MODELO_OPENAI,
    modelo_codigo: str = MODELO_CODIGO_PADRAO,
    dimensoes: int = DIMENSOES_PADRAO,
    versao_segmentacao: str = VERSAO_SEGMENTACAO_PADRAO,
    max_chars: int = 1200,
    overlap_chars: int = 200,
    lote_embeddings: int = 64,
) -> ResumoEmbeddings:
    """Popula modelos_embedding, acervo_trechos e acervo_embeddings de forma idempotente."""
    inicio_ts = time.monotonic()
    batch_id = f"emb-{uuid4().hex[:8]}"
    dsn = _normalizar_url_psycopg(database_url)
    client = OpenAI(api_key=openai_api_key)

    trechos_criados = 0
    embeddings_gerados = 0
    elementos_lidos = 0

    with psycopg.connect(dsn) as conn:
        with conn.cursor() as cur:
            # 1. Garante registro do modelo em public.modelos_embedding
            cur.execute(
                """
                INSERT INTO public.modelos_embedding (codigo, dimensoes, descricao)
                VALUES (%s, %s, %s)
                ON CONFLICT (codigo) DO NOTHING;
                """,
                (
                    modelo_codigo,
                    dimensoes,
                    f"OpenAI {modelo_openai} com truncamento Matryoshka nativo para {dimensoes} dimensoes",
                ),
            )

            # 2. Carrega elementos vigentes e autorizados ainda nao segmentados nesta versao
            cur.execute(
                """
                SELECT e.id, e.ordem, e.secao_hierarquia, e.pagina, e.conteudo_texto,
                       f.codigo_documento, f.titulo, f.formato
                FROM acervo_estruturado.documentos_elementos e
                JOIN acervo_estruturado.documentos_versoes v ON v.id = e.versao_documento_id
                JOIN catalogo_local.fontes_acervo f ON f.id = v.fonte_id
                WHERE f.autorizado = true
                  AND v.vigente = true
                  AND (f.vigencia_inicio IS NULL OR f.vigencia_inicio <= CURRENT_DATE)
                  AND (f.vigencia_fim IS NULL OR f.vigencia_fim >= CURRENT_DATE)
                  AND NOT EXISTS (
                      SELECT 1
                      FROM public.acervo_trechos t
                      WHERE t.elemento_id = e.id
                        AND t.versao_segmentacao = %s
                  )
                ORDER BY e.id;
                """,
                (versao_segmentacao,),
            )
            elementos = cur.fetchall()
            elementos_lidos = len(elementos)

            # 3. Segmenta e grava em public.acervo_trechos em lote de forma idempotente
            trechos_lote: list[tuple[int, int, str, int | None, str, str, str]] = []
            for el_id, el_ordem, secao, pagina, conteudo_texto, cod_doc, titulo, formato in elementos:
                texto_limpo = normalizar_conteudo_elemento(conteudo_texto, formato or "")
                pedacos = segmentar_texto(
                    texto_limpo,
                    max_chars=max_chars,
                    overlap_chars=overlap_chars,
                )
                if not pedacos:
                    continue

                pagina_ok = int(pagina) if (pagina is not None and int(pagina) > 0) else None
                sec_limpa = (secao or "").strip()
                ref = f"{cod_doc} | {sec_limpa}" if sec_limpa else f"{cod_doc} | elem#{el_ordem}"
                if pagina_ok is not None:
                    ref = f"{ref} | p.{pagina_ok}"

                cabecalho = f"[{cod_doc} - {titulo}] "
                for idx_chunk, pedaco in enumerate(pedacos):
                    conteudo_final = f"{cabecalho}{pedaco}".strip()
                    sha = hashlib.sha256(conteudo_final.encode("utf-8")).hexdigest()
                    trechos_lote.append(
                        (el_id, idx_chunk, conteudo_final, pagina_ok, ref, sha, versao_segmentacao)
                    )

            if trechos_lote:
                cur.execute(
                    "SELECT count(*) FROM public.acervo_trechos WHERE versao_segmentacao = %s;",
                    (versao_segmentacao,),
                )
                antes = int(cur.fetchone()[0])
                for pos in range(0, len(trechos_lote), 500):
                    cur.executemany(
                        """
                        INSERT INTO public.acervo_trechos
                            (elemento_id, ordem, conteudo, pagina, referencia_origem, sha256, versao_segmentacao)
                        VALUES (%s, %s, %s, %s, %s, %s, %s)
                        ON CONFLICT (elemento_id, ordem, versao_segmentacao) DO NOTHING;
                        """,
                        trechos_lote[pos : pos + 500],
                    )
                    conn.commit()
                cur.execute(
                    "SELECT count(*) FROM public.acervo_trechos WHERE versao_segmentacao = %s;",
                    (versao_segmentacao,),
                )
                depois = int(cur.fetchone()[0])
                trechos_criados = depois - antes
            print(f"[trechos] elementos={elementos_lidos} trechos_criados={trechos_criados}", flush=True)

            # 4. Busca trechos sem embedding para o modelo escolhido
            cur.execute(
                """
                SELECT t.id, t.conteudo
                FROM public.acervo_trechos t
                JOIN public.vw_acervo_recuperavel v ON v.id = t.id
                WHERE NOT EXISTS (
                    SELECT 1
                    FROM public.acervo_embeddings e
                    WHERE e.trecho_id = t.id
                      AND e.modelo_codigo = %s
                )
                ORDER BY t.id;
                """,
                (modelo_codigo,),
            )
            pendentes = cur.fetchall()

            # 5. Gera embeddings em lote via OpenAI API com retry e commit por lote
            for pos in range(0, len(pendentes), lote_embeddings):
                lote = pendentes[pos : pos + lote_embeddings]
                ids_lote = [row[0] for row in lote]
                textos_lote = [row[1] for row in lote]

                vetores: list[list[float]] | None = None
                ultimo_erro: Exception | None = None
                for tentativa in range(1, 5):
                    try:
                        resp = client.embeddings.create(
                            model=modelo_openai,
                            input=textos_lote,
                            dimensions=dimensoes,
                        )
                        vetores = [item.embedding for item in resp.data]
                        ultimo_erro = None
                        break
                    except Exception as exc:
                        ultimo_erro = exc
                        time.sleep(2 * tentativa)
                if ultimo_erro is not None or vetores is None:
                    raise ultimo_erro or RuntimeError("Falha ao gerar embeddings na OpenAI.")

                vetores_lote = [
                    (
                        trecho_id,
                        modelo_codigo,
                        dimensoes,
                        "[" + ",".join(f"{x:.8f}" for x in vetor) + "]",
                    )
                    for trecho_id, vetor in zip(ids_lote, vetores, strict=True)
                ]
                cur.executemany(
                    """
                    INSERT INTO public.acervo_embeddings
                        (trecho_id, modelo_codigo, dimensoes, embedding)
                    VALUES (%s, %s, %s, %s::vector)
                    ON CONFLICT (trecho_id, modelo_codigo) DO NOTHING;
                    """,
                    vetores_lote,
                )
                embeddings_gerados += len(vetores_lote)
                conn.commit()
                print(
                    f"[embeddings] {min(pos + lote_embeddings, len(pendentes))}/{len(pendentes)} processados",
                    flush=True,
                )

            # 6. Garante indice HNSW parcial compativel com public.buscar_acervo_vetorial
            cur.execute(
                f"""
                CREATE INDEX IF NOT EXISTS ix_acervo_embeddings_hnsw_large_{dimensoes}
                ON public.acervo_embeddings
                USING hnsw ((embedding::public.vector({dimensoes})) public.vector_cosine_ops)
                WHERE modelo_codigo = '{modelo_codigo}';
                """
            )

            duracao_ms = int((time.monotonic() - inicio_ts) * 1000)
            cur.execute(
                """
                INSERT INTO auditoria.pipeline_execucoes
                    (batch_id, pipeline_nome, ferramenta, etapa, status,
                     registros_lidos, registros_gravados, registros_duplicados_ignorados,
                     registros_erro, duracao_ms, tentativa, detalhes,
                     iniciado_em, finalizado_em)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s::json, now(), now());
                """,
                (
                    batch_id,
                    "gerar_embeddings_rag",
                    "python",
                    "rag_vetorial",
                    "concluida",
                    elementos_lidos,
                    embeddings_gerados,
                    0,
                    0,
                    duracao_ms,
                    1,
                    json.dumps(
                        {
                            "modelo_codigo": modelo_codigo,
                            "dimensoes": dimensoes,
                            "versao_segmentacao": versao_segmentacao,
                            "trechos_criados": trechos_criados,
                        }
                    ),
                ),
            )
            conn.commit()

    return ResumoEmbeddings(
        batch_id=batch_id,
        modelo_codigo=modelo_codigo,
        dimensoes=dimensoes,
        versao_segmentacao=versao_segmentacao,
        elementos_lidos=elementos_lidos,
        trechos_criados=trechos_criados,
        embeddings_gerados=embeddings_gerados,
        duracao_ms=int((time.monotonic() - inicio_ts) * 1000),
    )


def main(argv: list[str] | None = None) -> int:
    load_dotenv()
    parser = argparse.ArgumentParser(description="Gera trechos e embeddings OpenAI no pgvector")
    parser.add_argument("--database-url", default=os.getenv("DATABASE_URL", ""))
    parser.add_argument("--modelo", default=MODELO_OPENAI)
    parser.add_argument("--modelo-codigo", default=MODELO_CODIGO_PADRAO)
    parser.add_argument("--dimensoes", type=int, default=DIMENSOES_PADRAO)
    parser.add_argument("--versao-segmentacao", default=VERSAO_SEGMENTACAO_PADRAO)
    args = parser.parse_args(argv)

    api_key = os.getenv("OPENAI_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError("OPENAI_API_KEY nao definida no ambiente ou .env.")
    if not args.database_url:
        raise RuntimeError("DATABASE_URL nao definida.")

    res = gerar_trechos_e_embeddings(
        args.database_url,
        api_key,
        modelo_openai=args.modelo,
        modelo_codigo=args.modelo_codigo,
        dimensoes=args.dimensoes,
        versao_segmentacao=args.versao_segmentacao,
    )
    print(json.dumps(res.__dict__, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
