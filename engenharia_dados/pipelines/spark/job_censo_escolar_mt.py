# Job Spark (PySpark + Delta Lake): Censo Escolar INEP (MT Estadual) -> Silver Delta -> Gold Postgres
import json
from pathlib import Path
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

ETAPAS_MAP: tuple[tuple[tuple[str, ...], str], ...] = (
    (("IN_INF", "IN_COMUM_CRECHE", "IN_COMUM_PRE", "IN_ESP_EXCLUSIVA_CRECHE", "IN_ESP_EXCLUSIVA_PRE"), "Educacao Infantil"),
    (("IN_FUND_AI", "IN_COMUM_FUND_AI", "IN_ESP_EXCLUSIVA_FUND_AI"), "Ensino Fundamental - Anos Iniciais"),
    (("IN_FUND_AF", "IN_COMUM_FUND_AF", "IN_ESP_EXCLUSIVA_FUND_AF"), "Ensino Fundamental - Anos Finais"),
    (("IN_MED", "IN_COMUM_MEDIO_MEDIO", "IN_COMUM_MEDIO_INTEGRADO", "IN_COMUM_MEDIO_FIC", "IN_COMUM_MEDIO_NORMAL", "IN_ESP_EXCLUSIVA_MEDIO_MEDIO", "IN_ESP_EXCLUSIVA_MEDIO_INTEGR"), "Ensino Medio"),
    (("IN_EJA", "IN_COMUM_EJA_FUND", "IN_COMUM_EJA_MEDIO"), "Educacao de Jovens e Adultos (EJA)"),
    (("IN_ESP", "IN_ESPECIAL_EXCLUSIVA"), "Educacao Especial"),
)


def transformar_linha_censo(row: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
    """Converte registro normalizado do INEP para registros de dim_escola_mt e fato_censo_escolar_mt."""
    etapas = [
        nome
        for cols, nome in ETAPAS_MAP
        if any(str(row.get(col, "0")) in ("1", "True", "true") for col in cols)
    ]
    ano = int(row["NU_ANO_CENSO"])
    co_entidade = str(row["CO_ENTIDADE"]).strip()

    dim_escola = {
        "co_entidade": co_entidade,
        "no_entidade": str(row.get("NO_ENTIDADE", "")).strip(),
        "co_municipio": str(row.get("CO_MUNICIPIO", "")).strip(),
        "no_municipio": str(row.get("NO_MUNICIPIO", "Mato Grosso")).strip(),
        "dependencia_adm": "Estadual",
        "situacao_funcionamento": str(row.get("TP_SITUACAO_FUNCIONAMENTO", "1")).strip(),
        "etapas_ofertadas": etapas,
        "tempo_integral": bool(int(row.get("IN_TEMPO_INTEGRAL", 0) or 0)),
        "unidade_certificadora_eja": bool(int(row.get("IN_EJA", 0) or 0)),
        "ano_censo": ano,
        "is_current": True,
    }

    fato = {
        "ano_censo": ano,
        "co_entidade": co_entidade,
        "qt_mat_bas": int(row.get("QT_MAT_BAS", 0) or 0),
        "qt_mat_fund": int(row.get("QT_MAT_FUND", 0) or 0),
        "qt_mat_med": int(row.get("QT_MAT_MED", 0) or 0),
        "qt_mat_eja": int(row.get("QT_MAT_EJA", 0) or 0),
        "qt_mat_esp": int(row.get("QT_MAT_ESP", 0) or 0),
        "qt_doc_bas": int(row.get("QT_DOC_BAS", 0) or 0),
    }
    fato["row_hash"] = calcular_sha256_bytes(
        json.dumps({"dim": dim_escola, "fato": fato}, sort_keys=True).encode("utf-8")
    )
    return dim_escola, fato


def executar_job_censo_spark(
    caminho_entrada_csv: str,
    caminho_delta_silver: str,
    sessao_db: Session,
    *,
    separador: str = ";",
) -> dict[str, Any]:
    """Filtra MT Estadual no Spark, grava Delta Silver via MERGE INTO e faz UPSERT em Gold."""
    from delta.tables import DeltaTable
    from pyspark.sql import functions as F

    batch_id = f"spark-censo-{uuid4().hex[:8]}"
    inicio = time.monotonic()
    repo_aud = RepositorioPipelineAuditoria(sessao_db)

    spark = criar_sessao_spark("seduc-mt-censo-escolar")
    try:
        df_bruto = (
            spark.read.option("header", True)
            .option("sep", separador)
            .option("encoding", "latin1")
            .csv(caminho_entrada_csv)
        )
        total_lido = df_bruto.count()

        # Filtro oficial: Mato Grosso (CO_UF = 51) e Rede Estadual (TP_DEPENDENCIA = 2)
        df_mt = (
            df_bruto.filter((F.col("CO_UF") == "51") & (F.col("TP_DEPENDENCIA") == "2"))
            .dropDuplicates(["NU_ANO_CENSO", "CO_ENTIDADE"])
            .withColumn("ingested_at", F.current_timestamp())
        )

        if DeltaTable.isDeltaTable(spark, caminho_delta_silver):
            delta_tbl = DeltaTable.forPath(spark, caminho_delta_silver)
            (
                delta_tbl.alias("alvo")
                .merge(
                    df_mt.alias("origem"),
                    "alvo.NU_ANO_CENSO = origem.NU_ANO_CENSO AND alvo.CO_ENTIDADE = origem.CO_ENTIDADE",
                )
                .whenMatchedUpdateAll()
                .whenNotMatchedInsertAll()
                .execute()
            )
        else:
            df_mt.write.format("delta").mode("overwrite").save(caminho_delta_silver)

        linhas = [row.asDict() for row in df_mt.collect()]
        escolas: list[dict[str, Any]] = []
        fatos: list[dict[str, Any]] = []
        for linha in linhas:
            esc, fat = transformar_linha_censo(linha)
            escolas.append(esc)
            fatos.append(fat)

        gravados, ignorados = RepositorioGold(sessao_db).upsert_escolas_censo(escolas, fatos)
        duracao_ms = int((time.monotonic() - inicio) * 1000)
        repo_aud.registrar_execucao(
            batch_id=batch_id,
            pipeline_nome="spark_censo_escolar_mt",
            ferramenta="spark",
            etapa="silver_delta_e_gold",
            status="concluida",
            registros_lidos=total_lido,
            registros_gravados=gravados,
            registros_duplicados_ignorados=ignorados,
            duracao_ms=duracao_ms,
            detalhes={"silver_path": caminho_delta_silver, "total_mt_estadual": len(linhas)},
        )
        return {
            "batch_id": batch_id,
            "lidos": total_lido,
            "mt_estadual": len(linhas),
            "gravados": gravados,
            "ignorados": ignorados,
        }
    except Exception as exc:
        duracao_ms = int((time.monotonic() - inicio) * 1000)
        repo_aud.enviar_para_dlq(
            batch_id=batch_id,
            fonte="inep_censo_escolar",
            caminho_bruto=caminho_entrada_csv,
            etapa_falha="spark_censo_escolar_mt",
            tipo_erro=type(exc).__name__,
            mensagem_erro=str(exc),
        )
        repo_aud.registrar_execucao(
            batch_id=batch_id,
            pipeline_nome="spark_censo_escolar_mt",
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
        raise SystemExit("Uso: python -m engenharia_dados.pipelines.spark.job_censo_escolar_mt <csv> <delta_silver>")
    engine = criar_engine_dados()
    criar_tabelas_dados(engine)
    fabrica = criar_fabrica_sessao_dados(engine)
    with abrir_sessao_dados(fabrica) as sessao:
        resumo = executar_job_censo_spark(sys.argv[1], sys.argv[2], sessao)
        print(json.dumps(resumo, ensure_ascii=False))
