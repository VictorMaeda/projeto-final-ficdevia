# Testes de coleta, idempotencia, filtragem SEDUC-MT, LGPD e governanca do FNDE
import gzip
import io
import zipfile
from pathlib import Path

from sqlalchemy import select

from engenharia_dados.banco.conexao_dados import (
    criar_engine_dados,
    criar_fabrica_sessao_dados,
    criar_tabelas_dados,
)
from engenharia_dados.banco.modelos_dados import (
    FatoFndeMatriculaFundebSeduc,
    FatoFndeRepasseSeduc,
    FatoFndeSiopeSeduc,
    PipelineExecucao,
    RegistroDLQ,
)
from engenharia_dados.configuracao_dados import ConfiguracaoDados
from engenharia_dados.openmetadata.governanca_openmetadata import construir_payloads_governanca
from engenharia_dados.pipelines.coleta.coletor_fnde import (
    PRODUTOS_FNDE_SEDUC_MT,
    coletar_produto_antonieta_seduc,
)
from engenharia_dados.storage.silo_cliente import ClienteStorageLocal


def _obter_produto(produto_id: int):
    return next(p for p in PRODUTOS_FNDE_SEDUC_MT if p.produto_id == produto_id)


def _criar_sessao_memoria():
    engine = criar_engine_dados("sqlite:///:memory:")
    criar_tabelas_dados(engine)
    fabrica = criar_fabrica_sessao_dados(engine)
    return engine, fabrica()


def test_coleta_fundeb_gz_filtra_mt_estadual_e_garante_idempotencia(tmp_path: Path) -> None:
    engine, sessao = _criar_sessao_memoria()
    try:
        storage = ClienteStorageLocal(tmp_path / "silo")
        cfg = ConfiguracaoDados(url_banco="sqlite:///:memory:")

        csv_bruto = b"nu_ano_censo;sg_uf;no_municipio_ge;esfera_administrativa;ds_tipo_rede_educacao;ds_tipo_educacao;ds_tipo_ensino;ds_tipo_turma;ds_tipo_carga_horaria;ds_tipo_localizacao;qtd_matricula\n2025;MT;CUIABA;GOVERNO DO ESTADO;EDUCACAO PUBLICA;ENSINO REGULAR;ENSINO MEDIO;DEMAIS SEGMENTOS;INTEGRAL;URBANA;1234.50\n2025;MT;CUIABA;GOVERNO MUNICIPAL;EDUCACAO PUBLICA;ENSINO REGULAR;ENSINO FUNDAMENTAL;DEMAIS SEGMENTOS;PARCIAL;URBANA;999.00\n2025;MS;RIO VERDE DE MATO GROSSO;GOVERNO DO ESTADO;EDUCACAO PUBLICA;ENSINO REGULAR;ENSINO MEDIO;DEMAIS SEGMENTOS;PARCIAL;URBANA;500.00"

        arq_gz = tmp_path / "fundeb.txt.gz"
        with gzip.open(arq_gz, "wb") as gz:
            gz.write(csv_bruto)

        prod = _obter_produto(36)
        res1 = coletar_produto_antonieta_seduc(
            sessao, storage, prod, config=cfg, caminho_arquivo_local=arq_gz
        )
        assert res1["lidos"] == 3
        assert res1["seduc_mt"] == 1
        assert res1["gravados"] == 1
        assert res1["ignorados"] == 0

        res2 = coletar_produto_antonieta_seduc(
            sessao, storage, prod, config=cfg, caminho_arquivo_local=arq_gz
        )
        assert res2["seduc_mt"] == 1
        assert res2["gravados"] == 0
        assert res2["ignorados"] == 1

        linhas_db = list(sessao.scalars(select(FatoFndeMatriculaFundebSeduc)).all())
        assert len(linhas_db) == 1
        assert linhas_db[0].uf == "MT"
        assert float(linhas_db[0].qtd_matricula) == 1234.50
    finally:
        sessao.close()
        engine.dispose()


def test_coleta_salario_educacao_zip_e_pnae_com_mascara_lgpd(tmp_path: Path) -> None:
    engine, sessao = _criar_sessao_memoria()
    try:
        storage = ClienteStorageLocal(tmp_path / "silo")
        cfg = ConfiguracaoDados(url_banco="sqlite:///:memory:")

        buf_zip = io.BytesIO()
        with zipfile.ZipFile(buf_zip, "w") as zf:
            zf.writestr(
                "SALARIO_EDUCACAO_Quota_Ente.txt",
                "co_esfera_adm;ds_esfera_adm;co_municipio_fnde;co_municipio_ibge;co_uf_ibge;sg_uf;no_ente;an_exercicio;tp_origem;qt_matricula_considerada;vl_coeficiente;vl_estimativa;vl_repasse_pago;vl_diferenca\n1;Estadual;;;51;MT;GOVERNO ESTADUAL;2025;REAL;280000;0.1234;150000000.00;149000000.00;-1000000.00\n2;Municipal;510340;5103403;51;MT;CUIABA;2025;REAL;50000;0.05;30000000.00;30000000.00;0.00",
            )
        arq_zip = tmp_path / "sal_edu.zip"
        arq_zip.write_bytes(buf_zip.getvalue())

        res_sal = coletar_produto_antonieta_seduc(
            sessao, storage, _obter_produto(87), config=cfg, caminho_arquivo_local=arq_zip
        )
        assert res_sal["seduc_mt"] == 1
        assert res_sal["gravados"] == 1

        csv_pnae = b"Ano_Exercicio;UF;Municipio;Entidade_Responsavel;CNPJ_Responsavel;Quantidade_Alunos;Quantidade_Escolas;Valor_Repasse;Observacao\n2025;MT;CUIABA;SECRETARIA DE ESTADO DE EDUCACAO DE MATO GROSSO;03507415000810;327659;656;37184084.00;Contato gestor@seduc.exemplo.br CPF 529.982.247-25\n2025;MT;SAPEZAL;PREF MUN DE SAPEZAL;01614225000109;3484;12;318600.00;Municipal"
        arq_pnae = tmp_path / "pnae.txt.gz"
        with gzip.open(arq_pnae, "wb") as gz:
            gz.write(csv_pnae)

        res_pnae = coletar_produto_antonieta_seduc(
            sessao, storage, _obter_produto(82), config=cfg, caminho_arquivo_local=arq_pnae
        )
        assert res_pnae["seduc_mt"] == 1
        assert res_pnae["gravados"] == 1

        repasses = list(sessao.scalars(select(FatoFndeRepasseSeduc)).all())
        assert len(repasses) == 2
        pnae_row = next(r for r in repasses if r.programa == "PNAE")
        assert pnae_row.cnpj_entidade == "03507415000810"
        assert "[EMAIL_MASCARADO]" in pnae_row.dados_extras["Observacao"]
        assert "[CPF_MASCARADO]" in pnae_row.dados_extras["Observacao"]
    finally:
        sessao.close()
        engine.dispose()


def test_coleta_siope_estadual_e_falha_isolada_dlq(tmp_path: Path) -> None:
    engine, sessao = _criar_sessao_memoria()
    try:
        storage = ClienteStorageLocal(tmp_path / "silo")
        cfg = ConfiguracaoDados(url_banco="sqlite:///:memory:")

        csv_siope = b"TIPO;NUM_ANO;NUM_PERI;COD_UF;SIG_UF;COD_MUNI;NOM_MUNI;COD_INDI;COD_EXIB;NOM_INDI;COD_GRUP;NOM_GRUP_INDI;VAL_INDI;DT_ATUALIZACAO\nEstadual;2026;3;51;MT;;;5;1.5;Percentual de aplicacao VAAT FUNDEB;1;Indicadores FUNDEB;18,45;2026-12-07\nMunicipal;2026;3;51;MT;510618;Nova Lacerda;5;1.5;Percentual de aplicacao VAAT FUNDEB;1;Indicadores FUNDEB;15,00;2026-12-07"
        arq_siope = tmp_path / "siope.txt.gz"
        with gzip.open(arq_siope, "wb") as gz:
            gz.write(csv_siope)

        res_siope = coletar_produto_antonieta_seduc(
            sessao, storage, _obter_produto(54), config=cfg, caminho_arquivo_local=arq_siope
        )
        assert res_siope["seduc_mt"] == 1
        assert res_siope["gravados"] == 1
        itens = list(sessao.scalars(select(FatoFndeSiopeSeduc)).all())
        assert len(itens) == 1
        assert float(itens[0].valor) == 18.45

        res_erro = coletar_produto_antonieta_seduc(
            sessao,
            storage,
            _obter_produto(16),
            config=cfg,
            caminho_arquivo_local=tmp_path / "nao_existe.gz",
        )
        assert "erro" in res_erro
        dlqs = list(sessao.scalars(select(RegistroDLQ)).all())
        assert len(dlqs) == 1
        assert dlqs[0].fonte == "fnde_antonieta_16"

        execs = list(sessao.scalars(select(PipelineExecucao)).all())
        assert any(e.status == "falha" for e in execs)
    finally:
        sessao.close()
        engine.dispose()


def test_governanca_openmetadata_contem_fnde_e_seduc_mt() -> None:
    payload = construir_payloads_governanca()
    nomes_termos = {t["name"] for t in payload.termos}
    assert {"FNDE", "FUNDEB", "SIOPE", "CNPJ_SEDUC_MT"}.issubset(nomes_termos)
    nomes_pipelines = {p["name"] for p in payload.pipelines_spark}
    assert "spark_fnde_seduc" in nomes_pipelines
