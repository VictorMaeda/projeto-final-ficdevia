# Interface CLI unificada para operacao dos pipelines de dados e containers Docker
import argparse
import json
from pathlib import Path

from sqlalchemy.engine import make_url

from engenharia_dados.banco.conexao_dados import (
    abrir_sessao_dados,
    criar_engine_dados,
    criar_fabrica_sessao_dados,
    criar_tabelas_dados,
)
from engenharia_dados.catalogo.acervo_seduc_web import sincronizar_acervo_web_seduc
from engenharia_dados.catalogo.extrator_dres import popular_dim_dre
from engenharia_dados.catalogo.projetos_seduc import sincronizar_projetos_seduc
from engenharia_dados.catalogo.seed_demonstracao import executar_seed_ficticio_operacional
from engenharia_dados.catalogo.sincronizar_manifesto import sincronizar_acervo_local
from engenharia_dados.configuracao_dados import carregar_configuracao_dados
from engenharia_dados.pipelines.coleta.coletor_fnde import coletar_fnde_seduc_mt
from engenharia_dados.pipelines.coleta.coletor_inep_e_orcamento import (
    baixar_e_extrair_inep_2025,
    preparar_convenios_ckan_para_spark,
)
from engenharia_dados.pipelines.coleta.coletores import (
    coletar_agenda_secretario,
    coletar_ckan_mt,
    coletar_pncp_seduc,
    semear_dim_servico_seduc,
)
from engenharia_dados.pipelines.spark.job_metricas_solicitacoes import (
    consolidar_metricas_solicitacoes,
)
from engenharia_dados.recuperacao.pipeline_local import (
    consultar_acervo,
    criar_provedor_openai,
    indexar_acervo_pendente,
    indexar_versao,
    resultado_para_json,
    validar_banco_postgres,
)
from engenharia_dados.storage.silo_cliente import ClienteSilo


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="CLI Engenharia de Dados SEDUC-MT")
    sub = parser.add_subparsers(dest="comando", required=True)

    sub.add_parser("inicializar-buckets", help="Garante buckets no Silo (pgsty/silo)")
    sub.add_parser("preparar-ambiente", help="Cria schemas/tabelas Postgres, buckets Silo e seed SED01-10")

    p_acervo = sub.add_parser("sincronizar-acervo", help="Sincroniza acervo/MANIFEST.json")
    p_acervo.add_argument("--acervo", default=str(Path(__file__).resolve().parents[1] / "acervo docs seduc"), help="Diretorio do acervo")
    p_acervo.add_argument(
        "--apenas-local",
        action="store_true",
        help="Processa somente o manifesto local, sem tentar fontes web",
    )

    p_indexar = sub.add_parser(
        "indexar-versao",
        help="Gera chunks, trechos e embeddings para uma versao documental ja ingerida",
    )
    p_indexar.add_argument("--versao-documento-id", type=int, required=True)
    p_indexar.add_argument("--modelo", dest="modelo_codigo")
    p_indexar.add_argument("--dimensoes", type=int)
    p_indexar.add_argument("--database-url")
    p_indexar.add_argument("--database-name")

    p_indexar_acervo = sub.add_parser(
        "indexar-acervo",
        help="Indexa em lote todas as versoes vigentes e autorizadas elegiveis para RAG",
    )
    p_indexar_acervo.add_argument("--modelo", dest="modelo_codigo")
    p_indexar_acervo.add_argument("--dimensoes", type=int)
    p_indexar_acervo.add_argument("--database-url")
    p_indexar_acervo.add_argument("--database-name")

    p_consultar = sub.add_parser(
        "consultar-acervo",
        help="Consulta o acervo por texto usando embeddings e recuperacao PostgreSQL",
    )
    p_consultar.add_argument("--pergunta", required=True)
    p_consultar.add_argument("--modelo", dest="modelo_codigo")
    p_consultar.add_argument("--dimensoes", type=int)
    p_consultar.add_argument("--limite", type=int, default=5)
    p_consultar.add_argument("--database-url")
    p_consultar.add_argument("--database-name")
    sub.add_parser("listar-versoes-acervo", help="Lista IDs, fontes e elegibilidade das versões ingeridas")

    p_proj = sub.add_parser(
        "sincronizar-projetos",
        help="Ingere fontes web de projetos atuantes da SEDUC-MT e popula dim_projeto_seduc",
    )
    p_proj.add_argument(
        "--apenas-gold",
        action="store_true",
        help="Atualiza apenas dim_projeto_seduc na Gold sem baixar paginas/PDFs web",
    )

    p_dres = sub.add_parser("popular-dres", help="Extrai DREs do DOC15/NOVO e popula dim_dre")
    p_dres.add_argument("--acervo", default="../../acervo", help="Diretorio do acervo")

    sub.add_parser("coletar-fontes-abertas", help="Executa coletores CKAN, iCal e PNCP")
    p_fnde = sub.add_parser(
        "coletar-fnde-seduc",
        help="Extrai dados de MT/SEDUC-MT dos paineis FNDE (Antonieta de Barros e OData)",
    )
    p_fnde.add_argument(
        "--completo",
        action="store_true",
        help="Inclui bases historicas e arquivos maiores (PNAE demonstrativo, SIOPE receita)",
    )
    p_fnde.add_argument(
        "--apenas-bronze",
        action="store_true",
        help="Salva em Landing/Bronze e deixa carga Gold para o job Spark",
    )
    p_fnde.add_argument(
        "--grupo",
        choices=("fundeb", "repasses", "siope"),
        default=None,
        help="Filtra a coleta para um grupo especifico do FNDE",
    )
    sub.add_parser("coletar-inep-2025", help="Baixa Censo Escolar 2025 para Landing e Bronze Silo")
    sub.add_parser("preparar-convenios", help="Normaliza CSV de convenios CKAN na Bronze para o Spark")
    sub.add_parser("seed-demonstracao", help="Cria solicitacoes ficticias e consolida metricas Gold")
    sub.add_parser("consolidar-gold", help="Consolida metricas operacionais na Gold")

    args = parser.parse_args(argv)
    if args.comando == "sincronizar-acervo" and args.apenas_local:
        if not (Path(args.acervo) / "MANIFEST.json").is_file():
            parser.error("MANIFEST.json não encontrado no diretório do acervo local.")
    config = carregar_configuracao_dados()

    if args.comando == "listar-versoes-acervo":
        from sqlalchemy import select

        from engenharia_dados.banco.modelos_dados import DocumentoVersao

        fabrica = criar_fabrica_sessao_dados(criar_engine_dados())
        with abrir_sessao_dados(fabrica) as sessao:
            versoes = sessao.scalars(select(DocumentoVersao).order_by(DocumentoVersao.id)).all()
            print(json.dumps([{
                "id": v.id, "codigo": v.fonte.codigo_documento, "titulo": v.fonte.titulo,
                "vigente": v.vigente, "autorizado": v.fonte.autorizado,
                "confiavel": not v.nao_confiavel,
            } for v in versoes], ensure_ascii=False))
        return 0

    if args.comando in {"indexar-versao", "indexar-acervo", "consultar-acervo"}:
        modelo_codigo = (
            args.modelo_codigo
            if args.modelo_codigo is not None
            else config.openai_embedding_model
        )
        dimensoes = (
            args.dimensoes
            if args.dimensoes is not None
            else config.openai_embedding_dimensions
        )
        database_url = args.database_url or config.url_banco
        database_name = args.database_name or make_url(database_url).database
        if not database_name:
            raise RuntimeError("DATABASE_URL deve informar o nome do banco")
        engine = criar_engine_dados(database_url)
        fabrica = criar_fabrica_sessao_dados(engine)
        max_tentativas = 4 if args.comando in {"indexar-versao", "indexar-acervo"} else 1
        provedor = criar_provedor_openai(max_tentativas=max_tentativas)
        with abrir_sessao_dados(fabrica) as sessao:
            validar_banco_postgres(sessao, database_name)
            if args.comando == "indexar-versao":
                saida = indexar_versao(
                    sessao,
                    args.versao_documento_id,
                    modelo_codigo=modelo_codigo,
                    dimensoes=dimensoes,
                    provedor=provedor,
                )
            elif args.comando == "indexar-acervo":
                saida = indexar_acervo_pendente(
                    sessao,
                    modelo_codigo=modelo_codigo,
                    dimensoes=dimensoes,
                    provedor=provedor,
                )
            else:
                resultado = consultar_acervo(
                    sessao,
                    args.pergunta,
                    modelo_codigo=modelo_codigo,
                    dimensoes=dimensoes,
                    limite=args.limite,
                    provedor=provedor,
                )
                saida = resultado_para_json(resultado)
        print(json.dumps(saida, ensure_ascii=False))
        return 0

    if args.comando == "inicializar-buckets":
        criados = ClienteSilo(config).garantir_buckets()
        print(json.dumps({"buckets_criados": criados}, ensure_ascii=False))
        return 0

    if args.comando == "preparar-ambiente":
        engine = criar_engine_dados()
        criar_tabelas_dados(engine)
        fabrica = criar_fabrica_sessao_dados(engine)
        with abrir_sessao_dados(fabrica) as sessao:
            servicos = semear_dim_servico_seduc(sessao)
        criados = ClienteSilo(config).garantir_buckets()
        print(json.dumps({"servicos_seduc": servicos, "buckets_criados": criados}, ensure_ascii=False))
        return 0

    if args.comando == "sincronizar-acervo":
        engine = criar_engine_dados()
        criar_tabelas_dados(engine)
        fabrica = criar_fabrica_sessao_dados(engine)
        storage = ClienteSilo(config)
        storage.garantir_buckets()
        with abrir_sessao_dados(fabrica) as sessao:
            saida: dict[str, object] = {}
            if not args.apenas_local:
                res_web = sincronizar_acervo_web_seduc(sessao, storage, config=config)
                saida["acervo_web"] = res_web.__dict__
            acervo_path = Path(args.acervo)
            if (acervo_path / "MANIFEST.json").exists():
                res_local = sincronizar_acervo_local(sessao, storage, acervo_path, config=config)
                saida["acervo_local"] = res_local.__dict__
        print(json.dumps(saida, ensure_ascii=False))
        return 0

    if args.comando == "sincronizar-projetos":
        engine = criar_engine_dados()
        criar_tabelas_dados(engine)
        fabrica = criar_fabrica_sessao_dados(engine)
        storage = ClienteSilo(config)
        storage.garantir_buckets()
        with abrir_sessao_dados(fabrica) as sessao:
            res = sincronizar_projetos_seduc(
                sessao,
                storage,
                apenas_catalogo_gold=bool(args.apenas_gold),
                config=config,
            )
        print(json.dumps(res, ensure_ascii=False))
        return 0

    if args.comando == "popular-dres":
        engine = criar_engine_dados()
        criar_tabelas_dados(engine)
        fabrica = criar_fabrica_sessao_dados(engine)
        with abrir_sessao_dados(fabrica) as sessao:
            res = popular_dim_dre(sessao, Path(args.acervo))
        print(json.dumps(res, ensure_ascii=False))
        return 0

    if args.comando == "coletar-fontes-abertas":
        engine = criar_engine_dados()
        criar_tabelas_dados(engine)
        fabrica = criar_fabrica_sessao_dados(engine)
        storage = ClienteSilo(config)
        with abrir_sessao_dados(fabrica) as sessao:
            res = {
                "ckan": coletar_ckan_mt(sessao, storage, config=config),
                "pncp": coletar_pncp_seduc(sessao, storage, config=config),
            }
            try:
                res["agenda"] = coletar_agenda_secretario(sessao, storage, config=config)
            except Exception as exc:
                res["agenda_erro"] = str(exc)
        print(json.dumps(res, ensure_ascii=False))
        return 0

    if args.comando == "coletar-inep-2025":
        engine = criar_engine_dados()
        criar_tabelas_dados(engine)
        fabrica = criar_fabrica_sessao_dados(engine)
        storage = ClienteSilo(config)
        storage.garantir_buckets()
        with abrir_sessao_dados(fabrica) as sessao:
            res = baixar_e_extrair_inep_2025(
                sessao, storage, Path("/tmp/inep_2025"), config=config
            )
        print(json.dumps(res, ensure_ascii=False))
        return 0

    if args.comando == "coletar-fnde-seduc":
        engine = criar_engine_dados()
        criar_tabelas_dados(engine)
        fabrica = criar_fabrica_sessao_dados(engine)
        storage = ClienteSilo(config)
        storage.garantir_buckets()
        with abrir_sessao_dados(fabrica) as sessao:
            res = coletar_fnde_seduc_mt(
                sessao,
                storage,
                grupos=(args.grupo,) if args.grupo else None,
                apenas_prioritarios=not args.completo,
                persistir_gold=not args.apenas_bronze,
                config=config,
            )
        print(json.dumps(res, ensure_ascii=False))
        return 0

    if args.comando == "preparar-convenios":
        storage = ClienteSilo(config)
        res = preparar_convenios_ckan_para_spark(storage, config=config)
        print(json.dumps(res, ensure_ascii=False))
        return 0

    if args.comando == "seed-demonstracao":
        engine = criar_engine_dados()
        criar_tabelas_dados(engine)
        fabrica = criar_fabrica_sessao_dados(engine)
        storage = ClienteSilo(config)
        storage.garantir_buckets()
        with abrir_sessao_dados(fabrica) as sessao:
            res = executar_seed_ficticio_operacional(sessao, storage, config=config)
        print(json.dumps(res, ensure_ascii=False))
        return 0

    if args.comando == "consolidar-gold":
        engine = criar_engine_dados()
        criar_tabelas_dados(engine)
        fabrica = criar_fabrica_sessao_dados(engine)
        with abrir_sessao_dados(fabrica) as sessao:
            res = consolidar_metricas_solicitacoes(sessao)
        print(json.dumps(res, ensure_ascii=False))
        return 0

    return 1


if __name__ == "__main__":
    raise SystemExit(main())
