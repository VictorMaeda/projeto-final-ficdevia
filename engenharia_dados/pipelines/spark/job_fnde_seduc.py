# Job Spark (PySpark + Delta Lake): FNDE SEDUC-MT (Bronze -> Silver Delta -> Gold Postgres)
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
from engenharia_dados.configuracao_dados import ConfiguracaoDados, carregar_configuracao_dados
from engenharia_dados.pipelines.coleta.coletor_fnde import (
    PRODUTOS_FNDE_SEDUC_MT,
    ProdutoFndeConfig,
    normalizar_registro_fnde_fundeb,
    normalizar_registro_fnde_repasse,
    normalizar_registro_fnde_siope,
)
from engenharia_dados.pipelines.spark.sessao_spark import criar_sessao_spark
from engenharia_dados.storage.silo_cliente import ClienteSilo


def _listar_mais_recentes_fnde_bronze(config: ConfiguracaoDados) -> list[tuple[ProdutoFndeConfig, str]]:
    silo = ClienteSilo(config)
    encontrados: list[tuple[ProdutoFndeConfig, str]] = []
    paginador = silo._s3.get_paginator("list_objects_v2")
    for prod in PRODUTOS_FNDE_SEDUC_MT:
        prefixo = f"fnde/seduc_mt/{prod.grupo_destino}/{prod.nome_dataset}/"
        candidatos: list[dict[str, Any]] = []
        for pagina in paginador.paginate(Bucket=config.bucket_bronze, Prefix=prefixo):
            for obj in pagina.get("Contents", []):
                if str(obj.get("Key", "")).endswith(".csv"):
                    candidatos.append(obj)
        if candidatos:
            mais_recente = max(candidatos, key=lambda o: o["LastModified"])
            encontrados.append((prod, f"s3a://{config.bucket_bronze}/{mais_recente['Key']}"))
    return encontrados


def executar_job_fnde_spark(
    sessao_db: Session,
    *,
    config: ConfiguracaoDados | None = None,
    entradas: list[tuple[ProdutoFndeConfig, str]] | None = None,
    spark_session: Any | None = None,
) -> dict[str, Any]:
    """Processa CSVs FNDE SEDUC-MT da Bronze no Spark, grava Delta Silver via MERGE INTO e carrega Gold."""
    from delta.tables import DeltaTable
    from pyspark.sql import functions as F

    cfg = config or carregar_configuracao_dados()
    batch_id = f"spark-fnde-{uuid4().hex[:8]}"
    inicio = time.monotonic()
    repo_aud = RepositorioPipelineAuditoria(sessao_db)
    repo_gold = RepositorioGold(sessao_db)

    alvos = entradas if entradas is not None else _listar_mais_recentes_fnde_bronze(cfg)
    if not alvos:
        return {"batch_id": batch_id, "status": "sem_arquivos_bronze", "gravados": 0, "ignorados": 0}

    spark = spark_session or criar_sessao_spark("seduc-mt-fnde", config=cfg)
    total_lidos = 0
    total_gravados = 0
    total_ignorados = 0
    datasets_ok: list[str] = []

    try:
        for prod, uri_csv in alvos:
            df = spark.read.option("header", True).option("sep", ";").csv(uri_csv)
            if not df.columns:
                continue
            qtd_lida = df.count()
            total_lidos += qtd_lida
            if qtd_lida == 0:
                continue

            cols_concat = [F.coalesce(F.col(c).cast("string"), F.lit("")) for c in df.columns]
            df_dedup = (
                df.withColumn("chave_registro", F.sha2(F.concat_ws("|", *cols_concat), 256))
                .dropDuplicates(["chave_registro"])
                .withColumn("ingested_at", F.current_timestamp())
            )

            caminho_silver = (
                f"s3a://{cfg.bucket_silver}/fnde_seduc_mt/{prod.grupo_destino}/{prod.nome_dataset}"
            )
            if DeltaTable.isDeltaTable(spark, caminho_silver):
                delta_tbl = DeltaTable.forPath(spark, caminho_silver)
                (
                    delta_tbl.alias("alvo")
                    .merge(df_dedup.alias("origem"), "alvo.chave_registro = origem.chave_registro")
                    .whenMatchedUpdateAll()
                    .whenNotMatchedInsertAll()
                    .execute()
                )
            else:
                df_dedup.write.format("delta").mode("overwrite").save(caminho_silver)

            linhas = [r.asDict() for r in df_dedup.collect()]
            if prod.grupo_destino == "fundeb":
                recs = [normalizar_registro_fnde_fundeb(r, produto_id=prod.produto_id) for r in linhas]
                g, ig = repo_gold.upsert_fnde_matriculas_fundeb(recs)
            elif prod.grupo_destino == "siope":
                recs = [
                    normalizar_registro_fnde_siope(
                        r, dataset_origem=prod.nome_dataset, produto_id=prod.produto_id
                    )
                    for r in linhas
                ]
                g, ig = repo_gold.upsert_fnde_siope(recs)
            else:
                recs = [
                    normalizar_registro_fnde_repasse(
                        r,
                        programa=prod.programa,
                        dataset_origem=prod.nome_dataset,
                        produto_id=prod.produto_id,
                    )
                    for r in linhas
                ]
                g, ig = repo_gold.upsert_fnde_repasses(recs)

            total_gravados += g
            total_ignorados += ig
            datasets_ok.append(prod.nome_dataset)

        duracao_ms = int((time.monotonic() - inicio) * 1000)
        repo_aud.registrar_execucao(
            batch_id=batch_id,
            pipeline_nome="spark_fnde_seduc",
            ferramenta="spark",
            etapa="silver_delta_e_gold",
            status="concluida",
            registros_lidos=total_lidos,
            registros_gravados=total_gravados,
            registros_duplicados_ignorados=total_ignorados,
            duracao_ms=duracao_ms,
            detalhes={"datasets": datasets_ok},
        )
        return {
            "batch_id": batch_id,
            "datasets": datasets_ok,
            "lidos": total_lidos,
            "gravados": total_gravados,
            "ignorados": total_ignorados,
        }
    except Exception as exc:
        duracao_ms = int((time.monotonic() - inicio) * 1000)
        repo_aud.enviar_para_dlq(
            batch_id=batch_id,
            fonte="spark_fnde_seduc",
            caminho_bruto=f"s3a://{cfg.bucket_bronze}/fnde/seduc_mt/",
            etapa_falha="spark_fnde_seduc",
            tipo_erro=type(exc).__name__,
            mensagem_erro=str(exc),
        )
        repo_aud.registrar_execucao(
            batch_id=batch_id,
            pipeline_nome="spark_fnde_seduc",
            ferramenta="spark",
            etapa="silver_delta_e_gold",
            status="falha",
            registros_erro=1,
            duracao_ms=duracao_ms,
            erro=str(exc),
        )
        raise


if __name__ == "__main__":
    engine = criar_engine_dados()
    criar_tabelas_dados(engine)
    fabrica = criar_fabrica_sessao_dados(engine)
    with abrir_sessao_dados(fabrica) as sessao:
        print(json.dumps(executar_job_fnde_spark(sessao), ensure_ascii=False))
