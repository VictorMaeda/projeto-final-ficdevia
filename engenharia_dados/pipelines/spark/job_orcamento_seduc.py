# Job Spark (PySpark + Delta Lake): Transparencia MT (UO 14101), FNDE e Convenios -> Silver -> Gold
import json
import time
from typing import Any
from uuid import uuid4

from sqlalchemy.orm import Session

from engenharia_dados.banco.conexao_dados import (
    abrir_sessao_dados,
    criar_engine_dados,
    criar_fabrica_sessao_dados,
    criar_tabelas_dados,
)
from engenharia_dados.banco.repositorios_dados import (
    RepositorioGold,
    RepositorioPipelineAuditoria,
)
from engenharia_dados.pipelines.spark.sessao_spark import criar_sessao_spark
from engenharia_dados.storage.silo_cliente import calcular_sha256_bytes


def normalizar_registro_orcamento(row: dict[str, Any], fonte_origem: str) -> dict[str, Any]:
    """Padroniza registro financeiro gerando chave_natural e row_hash deterministicos."""
    exercicio = int(row.get("exercicio") or row.get("ano") or 2026)
    uo = str(row.get("uo") or "14101").strip()
    tipo_mov = str(row.get("tipo_movimento") or "despesa").strip().lower()
    programa = str(row.get("programa") or "533 - Educacao 10 Anos").strip()[:200]
    acao = str(row.get("acao") or "").strip()[:200] or None
    documento = str(row.get("documento_numero") or row.get("id_registro") or "").strip()

    chave_natural = calcular_sha256_bytes(
        f"{exercicio}|{uo}|{tipo_mov}|{programa}|{acao or ''}|{documento}".encode("utf-8")
    )
    payload_norm = {
        "chave_natural": chave_natural,
        "exercicio": exercicio,
        "uo": uo,
        "tipo_movimento": tipo_mov,
        "programa": programa,
        "acao": acao,
        "valor_planejado": float(row.get("valor_planejado") or 0.0),
        "valor_empenhado": float(row.get("valor_empenhado") or 0.0),
        "valor_pago": float(row.get("valor_pago") or 0.0),
        "fonte_origem": fonte_origem,
    }
    payload_norm["row_hash"] = calcular_sha256_bytes(
        json.dumps(payload_norm, sort_keys=True).encode("utf-8")
    )
    return payload_norm


def executar_job_orcamento_spark(
    caminho_entrada_csv: str,
    caminho_delta_silver: str,
    sessao_db: Session,
    *,
    fonte_origem: str = "transparencia_mt_uo_14101",
    separador: str = ";",
) -> dict[str, Any]:
    """Processa CSV financeiro no Spark (filtrando UO 14101), grava Delta Silver e Gold."""
    from delta.tables import DeltaTable
    from pyspark.sql import functions as F

    batch_id = f"spark-orc-{uuid4().hex[:8]}"
    inicio = time.monotonic()
    repo_aud = RepositorioPipelineAuditoria(sessao_db)
    spark = criar_sessao_spark("seduc-mt-orcamento")

    try:
        df = (
            spark.read.option("header", True)
            .option("sep", separador)
            .csv(caminho_entrada_csv)
        )
        total_lido = df.count()
        if "uo" in df.columns:
            df = df.filter(F.trim(F.col("uo")) == "14101")

        df = df.withColumn(
            "chave_dedup",
            F.sha2(
                F.concat_ws(
                    "|",
                    F.coalesce(F.col("exercicio").cast("string"), F.lit("2026")),
                    F.coalesce(F.col("uo").cast("string"), F.lit("14101")),
                    F.coalesce(F.col("tipo_movimento").cast("string"), F.lit("despesa")),
                    F.coalesce(F.col("programa").cast("string"), F.lit("")),
                    F.coalesce(F.col("documento_numero").cast("string"), F.lit("")),
                ),
                256,
            ),
        ).dropDuplicates(["chave_dedup"])

        if DeltaTable.isDeltaTable(spark, caminho_delta_silver):
            delta_tbl = DeltaTable.forPath(spark, caminho_delta_silver)
            (
                delta_tbl.alias("alvo")
                .merge(df.alias("origem"), "alvo.chave_dedup = origem.chave_dedup")
                .whenMatchedUpdateAll()
                .whenNotMatchedInsertAll()
                .execute()
            )
        else:
            df.write.format("delta").mode("overwrite").save(caminho_delta_silver)

        registros = [
            normalizar_registro_orcamento(r.asDict(), fonte_origem) for r in df.collect()
        ]
        gravados, ignorados = RepositorioGold(sessao_db).upsert_orcamento(registros)
        duracao_ms = int((time.monotonic() - inicio) * 1000)
        repo_aud.registrar_execucao(
            batch_id=batch_id,
            pipeline_nome="spark_orcamento_seduc",
            ferramenta="spark",
            etapa="silver_delta_e_gold",
            status="concluida",
            registros_lidos=total_lido,
            registros_gravados=gravados,
            registros_duplicados_ignorados=ignorados,
            duracao_ms=duracao_ms,
        )
        return {"batch_id": batch_id, "lidos": total_lido, "gravados": gravados, "ignorados": ignorados}
    except Exception as exc:
        duracao_ms = int((time.monotonic() - inicio) * 1000)
        repo_aud.enviar_para_dlq(
            batch_id=batch_id,
            fonte=fonte_origem,
            caminho_bruto=caminho_entrada_csv,
            etapa_falha="spark_orcamento_seduc",
            tipo_erro=type(exc).__name__,
            mensagem_erro=str(exc),
        )
        repo_aud.registrar_execucao(
            batch_id=batch_id,
            pipeline_nome="spark_orcamento_seduc",
            ferramenta="spark",
            etapa="silver_delta_e_gold",
            status="falha",
            registros_erro=1,
            duracao_ms=duracao_ms,
            erro=str(exc),
        )
        raise


if __name__ == "__main__":
    import sys

    if len(sys.argv) < 3:
        raise SystemExit("Uso: python -m engenharia_dados.pipelines.spark.job_orcamento_seduc <csv> <delta_silver>")
    engine = criar_engine_dados()
    criar_tabelas_dados(engine)
    fabrica = criar_fabrica_sessao_dados(engine)
    with abrir_sessao_dados(fabrica) as sessao:
        print(json.dumps(executar_job_orcamento_spark(sys.argv[1], sys.argv[2], sessao), ensure_ascii=False))
