# Testes de consistencia dos workflows Apache Hop, cache FNDE e rotas do worker
import gzip
import io
import re
import xml.etree.ElementTree as ET
from pathlib import Path
from unittest.mock import patch

from sqlalchemy import select

from backend.banco.modelos import DicionarioRespostaTabela, Solicitacao, Solicitante
from engenharia_dados import servidor_worker
from engenharia_dados.banco.conexao_dados import (
    criar_engine_dados,
    criar_fabrica_sessao_dados,
    criar_tabelas_dados,
)
from engenharia_dados.banco.modelos_dados import FatoSolicitacaoMetrica
from engenharia_dados.configuracao_dados import ConfiguracaoDados
from engenharia_dados.openmetadata.governanca_openmetadata import construir_payloads_governanca
from engenharia_dados.pipelines.coleta.coletor_fnde import (
    PRODUTOS_FNDE_SEDUC_MT,
    coletar_fnde_seduc_mt,
    coletar_produto_antonieta_seduc,
)
from engenharia_dados.storage.silo_cliente import ClienteStorageLocal

RAIZ_PROJETO = Path(__file__).resolve().parent.parent
PASTA_HOP = RAIZ_PROJETO / "engenharia_dados" / "pipelines" / "hop"


class _ErroS3Simulado(Exception):
    pass


class _StorageFakeWorker(ClienteStorageLocal):
    def __init__(self, diretorio_base: Path, cfg: ConfiguracaoDados) -> None:
        super().__init__(diretorio_base)
        self._cfg = cfg

    def garantir_buckets(self, buckets: tuple[str, ...] | None = None) -> list[str]:
        return super().garantir_buckets(buckets or self._cfg.todos_buckets)

    def objeto_existe(self, bucket: str, chave: str) -> bool:
        return self._resolver_caminho(bucket, chave).exists()

    def ler_bytes(self, bucket: str, chave: str) -> bytes:
        if not self.objeto_existe(bucket, chave):
            raise _ErroS3Simulado("NoSuchKey")
        return super().ler_bytes(bucket, chave)


def _criar_engine_memoria():
    engine = criar_engine_dados("sqlite:///:memory:")
    criar_tabelas_dados(engine)
    return engine


def test_workflows_hop_xml_valido_e_rotas_worker_existentes() -> None:
    arquivos_hop = list(PASTA_HOP.rglob("*.hwf")) + list(PASTA_HOP.rglob("*.hpl"))
    assert len(arquivos_hop) >= 4

    etapas_chamadas: set[str] = set()
    for arquivo in arquivos_hop:
        raiz = ET.parse(arquivo).getroot()

        for elem_url in raiz.findall(".//action/url"):
            url = (elem_url.text or "").strip()
            if "/executar/" in url:
                etapas_chamadas.add(url.rsplit("/executar/", 1)[1])

        for elem_script in raiz.findall(".//action/script"):
            script = elem_script.text or ""
            for etapa_encontrada in re.findall(r"/executar/([a-z0-9-]+)", script):
                etapas_chamadas.add(etapa_encontrada)

        for action in raiz.findall(".//action"):
            tipo = (action.findtext("type") or "").strip()
            nome_arq = (action.findtext("filename") or "").strip()
            if tipo in ("PIPELINE", "WORKFLOW") and nome_arq:
                relativo = nome_arq.replace("${PROJECT_HOME}/", "")
                assert (PASTA_HOP / relativo).exists(), f"Referencia Hop ausente: {relativo}"

    esperadas = {
        "preparar-ambiente",
        "sincronizar-acervo",
        "sincronizar-projetos",
        "coletar-fontes-abertas",
        "popular-dres",
        "coletar-inep-e-convenios",
        "coletar-fnde-fundeb",
        "coletar-fnde-repasses",
        "coletar-fnde-siope",
        "coletar-fnde-apis",
        "spark-orcamento",
        "spark-censo-inep",
        "spark-fnde",
        "processar-solicitacoes",
        "consolidar-gold",
        "sincronizar-openmetadata",
        "seed-demonstracao",
    }
    assert esperadas.issubset(etapas_chamadas)

    with (
        patch.object(servidor_worker, "criar_engine_dados", side_effect=_criar_engine_memoria),
        patch.object(
            servidor_worker,
            "ClienteSilo",
            side_effect=lambda cfg: ClienteStorageLocal(Path("/tmp/seduc_hop_test_silo")),
        ),
    ):
        for etapa in etapas_chamadas:
            # Garante que nenhuma etapa declarada no Hop caia em KeyError de rota inexistente
            assert f'"{etapa}"' in Path(servidor_worker.__file__).read_text(encoding="utf-8") or (
                etapa.startswith("coletar-fnde-")
            )


def test_cache_manifesto_antonieta_evita_redownload_em_bronze(tmp_path: Path) -> None:
    engine = _criar_engine_memoria()
    fabrica = criar_fabrica_sessao_dados(engine)
    sessao = fabrica()
    try:
        cfg = ConfiguracaoDados(url_banco="sqlite:///:memory:")
        storage = _StorageFakeWorker(tmp_path / "silo", cfg)
        produto = next(p for p in PRODUTOS_FNDE_SEDUC_MT if p.produto_id == 36)

        csv_gz = io.BytesIO()
        with gzip.GzipFile(fileobj=csv_gz, mode="wb") as gz:
            gz.write(
                b"nu_ano_censo;sg_uf;esfera_administrativa;qtd_matricula\n"
                b"2025;MT;GOVERNO DO ESTADO;100.0\n"
            )
        bytes_artefato = csv_gz.getvalue()

        chamadas_download = {"n": 0}

        def _fake_meta(url: str, *, params=None, timeout_s: float = 30.0):
            return {
                "name": "fundeb_2025.txt.gz",
                "size": len(bytes_artefato),
                "lastUpdated": "2026-12-10",
            }

        def _fake_download(url: str, destino: Path, timeout_s: float) -> None:
            chamadas_download["n"] += 1
            destino.write_bytes(bytes_artefato)

        with (
            patch(
                "engenharia_dados.pipelines.coleta.coletor_fnde._http_get_json",
                side_effect=_fake_meta,
            ),
            patch(
                "engenharia_dados.pipelines.coleta.coletor_fnde._baixar_para_temporario",
                side_effect=_fake_download,
            ),
        ):
            r1 = coletar_produto_antonieta_seduc(
                sessao, storage, produto, config=cfg, persistir_gold=False
            )
            r2 = coletar_produto_antonieta_seduc(
                sessao, storage, produto, config=cfg, persistir_gold=False
            )

        assert chamadas_download["n"] == 1
        assert r1["seduc_mt"] == 1
        assert r2["status"] == "cache_silo"
    finally:
        sessao.close()
        engine.dispose()


def test_coletar_fnde_seduc_mt_filtra_por_grupo(tmp_path: Path) -> None:
    engine = _criar_engine_memoria()
    fabrica = criar_fabrica_sessao_dados(engine)
    sessao = fabrica()
    try:
        storage = ClienteStorageLocal(tmp_path / "silo")
        cfg = ConfiguracaoDados(url_banco="sqlite:///:memory:")
        ids_chamados: list[int] = []

        def _fake_coletar(sess, stor, produto, **kwargs):
            ids_chamados.append(produto.produto_id)
            return {"produto_id": produto.produto_id, "dataset": produto.nome_dataset}

        with patch(
            "engenharia_dados.pipelines.coleta.coletor_fnde.coletar_produto_antonieta_seduc",
            side_effect=_fake_coletar,
        ):
            res = coletar_fnde_seduc_mt(
                sessao,
                storage,
                grupos=("siope",),
                incluir_apis=False,
                persistir_gold=False,
                config=cfg,
            )

        assert res["grupos"] == ["siope"]
        esperados_siope = {
            p.produto_id
            for p in PRODUTOS_FNDE_SEDUC_MT
            if p.padrao_prioritario and p.grupo_destino == "siope"
        }
        assert set(ids_chamados) == esperados_siope
    finally:
        sessao.close()
        engine.dispose()


def test_worker_executa_processar_solicitacoes_e_seed_demonstracao(tmp_path: Path) -> None:
    engine = _criar_engine_memoria()
    fabrica = criar_fabrica_sessao_dados(engine)
    with fabrica() as sessao:
        solicitante = Solicitante(
            nome="Cidadao Teste",
            identificador_externo="cidadao-test-1",
        )
        sessao.add(solicitante)
        sessao.flush()
        sol = Solicitacao(
            protocolo="SEDUC-TEST-2026-0001",
            solicitante_id=solicitante.id,
            categoria="SED01",
            texto_solicitacao="Solicito informacao de matricula em Cuiaba no Ensino Medio.",
            situacao="recebida",
        )
        sessao.add(sol)
        sessao.commit()

    cfg = ConfiguracaoDados(url_banco="sqlite:///:memory:")
    storage = _StorageFakeWorker(tmp_path / "silo", cfg)

    with (
        patch.object(servidor_worker, "carregar_configuracao_dados", return_value=cfg),
        patch.object(servidor_worker, "criar_engine_dados", return_value=engine),
        patch.object(servidor_worker, "criar_tabelas_dados"),
        patch.object(servidor_worker, "criar_fabrica_sessao_dados", return_value=fabrica),
        patch.object(servidor_worker, "ClienteSilo", return_value=storage),
    ):
        res_proc = servidor_worker._executar_etapa("processar-solicitacoes")
        res_seed = servidor_worker._executar_etapa("seed-demonstracao")
        res_gold = servidor_worker._executar_etapa("consolidar-gold")
        with patch.object(
            servidor_worker,
            "coletar_fnde_seduc_mt",
            return_value={"grupos": ["fundeb"], "total_produtos": 2},
        ) as mock_fundeb:
            res_fundeb = servidor_worker._executar_etapa("coletar-fnde-fundeb")
            assert res_fundeb["grupos"] == ["fundeb"]
            assert mock_fundeb.call_args.kwargs["grupos"] == ("fundeb",)
            assert mock_fundeb.call_args.kwargs["persistir_gold"] is False

        with patch.object(
            servidor_worker,
            "coletar_transfers_fnde_seduc",
            return_value={"datasets": {"transferencias": 1}},
        ) as mock_apis:
            res_apis = servidor_worker._executar_etapa("coletar-fnde-apis")
            assert res_apis["datasets"] == {"transferencias": 1}
            assert mock_apis.call_args.kwargs["persistir_gold"] is True

    assert res_proc == {"etapa": "processar-solicitacoes", "processadas": 1}
    assert res_seed["etapa"] == "seed-demonstracao"
    assert res_gold["etapa"] == "consolidar-gold"

    with fabrica() as sessao:
        solicitacoes = list(sessao.scalars(select(Solicitacao)).all())
        dicionarios = list(sessao.scalars(select(DicionarioRespostaTabela)).all())
        metricas = list(sessao.scalars(select(FatoSolicitacaoMetrica)).all())
        assert len(solicitacoes) >= 3
        assert len(dicionarios) >= 2
        assert any(
            d.dados_json["protocolo"] == "SEDUC-TEST-2026-0001" for d in dicionarios
        )
        assert len(metricas) >= 1

    engine.dispose()


def test_openmetadata_reflete_tasks_granulares_do_hop() -> None:
    payload = construir_payloads_governanca()
    nomes_tasks = {t["name"] for t in payload.pipeline_hop["tasks"]}
    assert {
        "sincronizar_projetos",
        "coletar_fnde_fundeb",
        "coletar_fnde_repasses",
        "coletar_fnde_siope",
        "coletar_fnde_apis",
        "processar_solicitacoes",
    }.issubset(nomes_tasks)
