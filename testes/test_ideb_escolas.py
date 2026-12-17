"""Integração da consulta pública de escolas com as edições do IDEB."""

import pytest

from engenharia_dados.banco.modelos_dados import DimEscolaMt
from testes.test_seguranca_e_fluxos_portal import _criar_cliente

INICIAIS = "Ensino Fundamental - Anos Iniciais"
MEDIO = "Ensino Medio"


@pytest.fixture
def escolas(tmp_path):
    client = _criar_cliente(tmp_path)
    with client.app.state.session_factory.begin() as sessao:
        for codigo, nome, municipio, etapas in [
            ("1", "Escola A", "Cuiabá", [INICIAIS, MEDIO]),
            ("2", "Escola B", "Cuiabá", [MEDIO]),
            ("3", "Escola C", "Sinop", [MEDIO]),
            ("4", "Escola D", "Sinop", ["EJA"]),
        ]:
            sessao.add(
                DimEscolaMt(
                    co_entidade=codigo,
                    no_entidade=nome,
                    no_municipio=municipio,
                    co_municipio="5103403" if municipio == "Cuiabá" else "5107909",
                    etapas_ofertadas=etapas,
                    dependencia_adm="Estadual",
                    situacao_funcionamento="1",
                    tempo_integral=codigo == "1",
                    ano_censo=2025,
                    is_current=True,
                )
            )
    return client


@pytest.fixture
def portal(escolas):
    with escolas.app.state.engine.begin() as conn:
        conn.exec_driver_sql(
            "CREATE TABLE fato_ideb_escola_mt (co_entidade TEXT, ano INT, etapa TEXT, "
            "rede TEXT, ideb_observado NUMERIC, meta_ideb NUMERIC)"
        )
        conn.exec_driver_sql(
            "INSERT INTO fato_ideb_escola_mt VALUES (?, ?, ?, ?, ?, ?)",
            [
                ("1", 2025, "anos_iniciais", "Estadual", 6.3, 7.0),
                ("1", 2025, "ensino_medio", "Estadual", 4.1, 4.5),
                ("2", 2025, "ensino_medio", "Estadual", 5.5, 5.5),
                ("3", 2025, "ensino_medio", "Estadual", None, 6.0),
                ("3", 2023, "ensino_medio", "Estadual", 5.8, None),
                ("2", 2023, "ensino_medio", "Estadual", 0.0, None),
                ("4", 2027, "anos_finais", "Municipal", 9.0, None),
            ],
        )
    with escolas:
        yield escolas


def buscar(portal, **filtros):
    resposta = portal.get("/api/escolas", params=filtros)
    assert resposta.status_code == 200, resposta.text
    return resposta.json()


def ids(portal, **filtros):
    return [item["id"] for item in buscar(portal, **filtros)["items"]]


def test_escolas_sem_tabela_ideb(escolas):
    with escolas:
        dados = buscar(escolas)
    assert dados["total"] == 4
    assert dados["ideb_anos"] == []
    assert all(escola["ideb"] is None for escola in dados["items"])


def test_edicao_automatica_e_notas_por_etapa(portal):
    dados = buscar(portal)
    assert dados["ideb_anos"] == [2025, 2023]
    assert dados["ideb_ano"] == 2025
    assert dados["total"] == len(dados["items"]) == 4
    assert dados["items"][0]["ideb"] == {
        "ano": 2025,
        "notas": {"anos_iniciais": 6.3, "ensino_medio": 4.1},
    }
    assert ids(portal, ideb_status="com_nota") == ["1", "2"]
    assert ids(portal, ideb_status="sem_nota") == ["3", "4"]
    assert ids(portal, ideb_ano=2023, ideb_min=5) == ["3"]
    assert ids(portal, ideb_ano=2023, ideb_max=0) == ["2"]


def test_faixa_deve_corresponder_a_uma_mesma_etapa(portal):
    assert ids(portal, ideb_min=5, ideb_max=6) == ["2"]
    assert ids(portal, etapa=MEDIO, ideb_min=5) == ["2"]
    assert ids(portal, etapa=[MEDIO, INICIAIS], ideb_min=6.3, ideb_max=6.3) == ["1"]
    assert ids(portal, etapa="EJA", ideb_status="com_nota") == []
    dados = buscar(portal, municipio="Cuiabá", tempo_integral=True, ideb_min=4, etapa=MEDIO)
    assert dados["items"][0]["ideb"]["notas"] == {"ensino_medio": 4.1}
    assert dados["counts"] == {"total": 1, "cities": 1, "full_time": 1, "eja_certifier": 0}
    assert [grupo["count"] for grupo in dados["map_clusters"]] == [1]
    assert dados["map_clusters"][0]["schools"][0]["id"] == "1"


def test_ordenacao_respeita_faixa_etapa_e_ausencia_de_nota(portal):
    assert ids(portal, ordenar="ideb_desc") == ["1", "2", "3", "4"]
    assert ids(portal, ordenar="ideb_asc") == ["1", "2", "3", "4"]
    assert ids(portal, ordenar="ideb_desc", etapa=MEDIO) == ["2", "1", "3"]
    assert ids(portal, ordenar="ideb_asc", ideb_min=5) == ["2", "1"]
    assert ids(portal, ordenar="ideb_desc", ideb_max=6) == ["2", "1"]


@pytest.mark.parametrize(
    "params",
    [
        {"ideb_min": -1},
        {"ideb_max": 11},
        {"ideb_min": 6, "ideb_max": 5},
        {"ideb_ano": 2024},
        {"ideb_status": "sem_nota", "ideb_min": 0},
    ],
)
def test_filtros_invalidos(portal, params):
    assert portal.get("/api/escolas", params=params).status_code == 422
