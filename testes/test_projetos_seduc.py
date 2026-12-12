# Testes de extracao Portal MT / Liferay HTML, ingestao idempotente e consulta de projetos atuantes SEDUC-MT
import json
from pathlib import Path
from unittest.mock import patch

from sqlalchemy import select

from engenharia_dados import servidor_worker
from engenharia_dados.banco.conexao_dados import (
    criar_engine_dados,
    criar_fabrica_sessao_dados,
    criar_tabelas_dados,
)
from engenharia_dados.banco.modelos_dados import (
    DimDre,
    DimEscolaMt,
    DimProjetoSeduc,
    DocumentoElemento,
    FonteAcervo,
)
from engenharia_dados.catalogo import projetos_seduc
from engenharia_dados.catalogo.acervo_seduc_web import _extrair_slug_portal_mt
from engenharia_dados.catalogo.projetos_seduc import (
    CATALOGO_FONTES_PROJETOS_SEDUC,
    CATALOGO_PROJETOS_SEDUC,
    consultar_projetos_seduc,
    sincronizar_projetos_seduc,
)
from engenharia_dados.cli import main as cli_main
from engenharia_dados.configuracao_dados import ConfiguracaoDados
from engenharia_dados.extracao.extratores import extrair_conteudo_multiformato
from engenharia_dados.storage.silo_cliente import ClienteStorageLocal


def _criar_engine_memoria():
    engine = criar_engine_dados("sqlite:///:memory:")
    criar_tabelas_dados(engine)
    return engine


def _payload_portal_mt_pre_enem() -> bytes:
    dados = {
        "slug": "ingressar-no-pre-enem-digital",
        "name": "Ingressar no Pre-Enem Digital",
        "description": "Curso preparatorio gratuito para o ENEM destinado a estudantes da rede estadual.",
        "isFree": True,
        "isOnline": True,
        "isDigital": True,
        "targets": ["Cidadao", "Estudante"],
        "link": "https://portal.mt.gov.br/app/ingressar-no-pre-enem-digital",
        "department": {"name": "SECRETARIA DE ESTADO DE EDUCACAO"},
        "info": [
            {
                "title": "Quem pode utilizar este servico?",
                "text": "<p>Estudantes do <strong>3o ano do Ensino Medio</strong> e EJA da rede estadual.</p>",
            },
            {
                "title": "Outras Informacoes",
                "text": "<p>Auloes presenciais semanais nas 14 DREs e na DME Metropolitana em Cuiaba.</p>",
            },
        ],
        "steps": [
            {
                "name": "Atendimento Aplicativo MT Cidadao",
                "channel": "online",
                "htmlContent": "<p>Acesse o app MT Cidadao, selecione SEDUC e clique em Ingressar no Pre-ENEM digital.</p>",
            },
            {
                "name": "Atendimento Presencial",
                "channel": "in_person",
                "htmlContent": "<p>Informe a Coordenacao Pedagogica da sua escola estadual em Cuiaba ou interior.</p>",
            },
        ],
        "departmentSections": [
            {
                "name": "Escola Estadual Liceu Cuiabano",
                "address": "Av. Getulio Vargas, s/n",
                "district": "Centro",
                "city": "Cuiaba",
                "openingTime": "07h as 18h",
                "active": True,
            },
            {
                "name": "Escola Estadual Presidente Medici",
                "address": "Av. Mato Grosso, 500",
                "district": "Centro",
                "city": "Cuiaba",
                "openingTime": "07h as 18h",
                "active": True,
            },
        ],
    }
    return json.dumps(dados, ensure_ascii=False).encode("utf-8")


def _payload_html_transporte() -> bytes:
    return (
        "<html><body>"
        "<header><nav><ul><li>Menu Irrelevante</li></ul></nav></header>"
        "<main><section id='content'>"
        "<h1>TRANSPORTE ESCOLAR</h1>"
        "<p>O Transporte Escolar e direito dos estudantes residentes em zona rural, "
        "locais de dificil acesso e com deficiencia ou mobilidade reduzida nos 142 municipios.</p>"
        "<p>Executado em parceria com as prefeituras pelo Programa Caminho da Escola e Sistema Transcolar, "
        "com veiculos rodoviarios e fluviais.</p>"
        "<div class='journal-content-article'>"
        "Atendimento para estudantes da Educacao Basica e Educacao do Campo no interior de Mato Grosso."
        "</div>"
        "</section></main>"
        "<footer><p>Rodape institucional</p></footer>"
        "</body></html>"
    ).encode("utf-8")


def test_extratores_portal_mt_json_e_html_liferay() -> None:
    res_json = extrair_conteudo_multiformato(
        "WEB_PROJ_15.json",
        _payload_portal_mt_pre_enem(),
        "json",
    )
    tipos = {el.tipo_elemento for el in res_json.elementos}
    assert {
        "portal_mt_resumo",
        "portal_mt_info",
        "portal_mt_etapa",
        "portal_mt_unidades",
    }.issubset(tipos)
    assert "<p>" not in res_json.texto_consolidado
    assert "Escola Estadual Liceu Cuiabano" in res_json.texto_consolidado
    assert "MT Cidadao" in res_json.texto_consolidado

    res_html = extrair_conteudo_multiformato(
        "WEB_PROJ_07.html",
        _payload_html_transporte(),
        "html",
    )
    assert "Menu Irrelevante" not in res_html.texto_consolidado
    assert "Rodape institucional" not in res_html.texto_consolidado
    assert "zona rural" in res_html.texto_consolidado
    assert "Sistema Transcolar" in res_html.texto_consolidado
    assert "Educacao do Campo" in res_html.texto_consolidado


def test_extrair_slug_portal_mt_suporta_rotas_app_e_catalog() -> None:
    assert (
        _extrair_slug_portal_mt("https://portal.mt.gov.br/catalog/ingressar-no-pre-enem-digital")
        == "ingressar-no-pre-enem-digital"
    )
    assert (
        _extrair_slug_portal_mt(
            "https://portal.mt.gov.br/app/catalog/educacao-e-pesquisa/ingressar-no-pre-enem-digital"
        )
        == "ingressar-no-pre-enem-digital"
    )
    assert _extrair_slug_portal_mt("https://www3.seduc.mt.gov.br/padis") is None


def test_sincronizar_projetos_idempotente_e_responde_exemplos_cidadao(tmp_path: Path) -> None:
    engine = _criar_engine_memoria()
    fabrica = criar_fabrica_sessao_dados(engine)
    storage = ClienteStorageLocal(tmp_path / "silo")
    cfg = ConfiguracaoDados(url_banco="sqlite:///:memory:")
    storage.garantir_buckets(cfg.todos_buckets)

    payload_pre_enem = _payload_portal_mt_pre_enem()
    payload_transporte = _payload_html_transporte()

    def _fake_download(url: str, *, timeout: float = 60.0):
        if "pre-enem" in url:
            if "portal.mt.gov.br" in url:
                return payload_pre_enem, "application/json", "json"
            return (
                b"<html><body><main><h1>Pre-Enem Digit@l MT</h1>"
                b"<p>Auloes presenciais em Cuiaba (DME) e nas 14 DREs, mais plataforma online.</p>"
                b"</main></body></html>",
                "text/html",
                "html",
            )
        if "transporte" in url or "nucleacao" in url or "alternancia" in url:
            return payload_transporte, "text/html", "html"
        return (
            f"<html><body><main><h1>Projeto SEDUC</h1><p>Fonte: {url}</p></main></body></html>".encode(
                "utf-8"
            ),
            "text/html",
            "html",
        )

    with patch("engenharia_dados.catalogo.acervo_seduc_web._baixar_fonte_web", side_effect=_fake_download):
        with fabrica() as sessao:
            sessao.add(
                DimDre(
                    codigo_dre="DRE_METROPOLITANA",
                    nome="DME Metropolitana",
                    municipio_sede="Cuiaba",
                    endereco="Centro Politico Administrativo",
                    telefone="(65) 3613-6300",
                    email="cba.coger@edu.mt.gov.br",
                    fonte_codigo="DOC15",
                    vigente=True,
                )
            )
            sessao.add(
                DimEscolaMt(
                    co_entidade="51000001",
                    no_entidade="EE Liceu Cuiabano Maria de Arruda Muller",
                    co_municipio="5103403",
                    no_municipio="Cuiaba",
                    dependencia_adm="Estadual",
                    situacao_funcionamento="Em Atividade",
                    etapas_ofertadas=["Ensino Medio"],
                    tempo_integral=True,
                    unidade_certificadora_eja=False,
                    ano_censo=2025,
                    is_current=True,
                )
            )
            sessao.commit()

            res1 = sincronizar_projetos_seduc(sessao, storage, config=cfg)
            res2 = sincronizar_projetos_seduc(sessao, storage, config=cfg)

            assert res1["projetos_gold"]["total"] == len(CATALOGO_PROJETOS_SEDUC)
            assert res1["projetos_gold"]["gravados"] == len(CATALOGO_PROJETOS_SEDUC)
            assert res2["projetos_gold"]["gravados"] == 0
            assert res2["projetos_gold"]["ignorados"] == len(CATALOGO_PROJETOS_SEDUC)

            assert res1["fontes_web"]["total_fontes"] == len(CATALOGO_FONTES_PROJETOS_SEDUC)
            assert res1["fontes_web"]["novas_versoes"] == len(CATALOGO_FONTES_PROJETOS_SEDUC)
            assert res1["fontes_web"]["erros_dlq"] == 0
            assert res2["fontes_web"]["duplicadas_ignoradas"] == len(CATALOGO_FONTES_PROJETOS_SEDUC)

            projetos_db = list(sessao.scalars(select(DimProjetoSeduc)).all())
            fontes_db = list(sessao.scalars(select(FonteAcervo)).all())
            elementos_db = list(sessao.scalars(select(DocumentoElemento)).all())
            assert len(projetos_db) == len(CATALOGO_PROJETOS_SEDUC)
            assert len(fontes_db) == len(CATALOGO_FONTES_PROJETOS_SEDUC)
            assert len(elementos_db) >= len(CATALOGO_FONTES_PROJETOS_SEDUC)

            # Exemplo 1 do cidadao: transporte escolar no interior
            resp_transporte = consultar_projetos_seduc(
                sessao,
                "Moro longe da escola, no interior, quais opcoes de transporte eu tenho?",
            )
            codigos_transporte = [p["codigo_projeto"] for p in resp_transporte["projetos"]]
            assert "PROJ_TRANSPORTE_ESCOLAR" in codigos_transporte
            assert any(
                c in codigos_transporte
                for c in ("PROJ_PEDAGOGIA_ALTERNANCIA", "PROJ_NUCLEACAO_CAMPO")
            )
            assert any(
                "zona rural" in t["conteudo"].lower()
                for t in resp_transporte["trechos_acervo"]
            )

            # Exemplo 2 do cidadao: preparacao para o Enem em Cuiaba
            resp_enem = consultar_projetos_seduc(
                sessao,
                "Onde posso colocar meu filho pra se preparar pro Enem aqui em Cuiaba?",
            )
            codigos_enem = [p["codigo_projeto"] for p in resp_enem["projetos"]]
            assert "PROJ_PRE_ENEM_DIGITAL" in codigos_enem
            assert any(
                "Liceu Cuiabano" in t["conteudo"] for t in resp_enem["trechos_acervo"]
            )
            assert any(d["codigo_dre"] == "DRE_METROPOLITANA" for d in resp_enem["dres_relacionadas"])
            assert any("Liceu Cuiabano" in e["nome"] for e in resp_enem["escolas_relacionadas"])

    engine.dispose()


class _StorageTeste(ClienteStorageLocal):
    def __init__(self, diretorio_base: Path, cfg: ConfiguracaoDados) -> None:
        super().__init__(diretorio_base)
        self._cfg = cfg

    def garantir_buckets(self, buckets: tuple[str, ...] | None = None) -> list[str]:
        return super().garantir_buckets(buckets or self._cfg.todos_buckets)


def test_cli_e_worker_sincronizam_projetos(tmp_path: Path) -> None:
    engine = _criar_engine_memoria()
    fabrica = criar_fabrica_sessao_dados(engine)
    cfg = ConfiguracaoDados(url_banco="sqlite:///:memory:")
    storage = _StorageTeste(tmp_path / "silo", cfg)

    with (
        patch.object(servidor_worker, "carregar_configuracao_dados", return_value=cfg),
        patch.object(servidor_worker, "criar_engine_dados", return_value=engine),
        patch.object(servidor_worker, "criar_tabelas_dados"),
        patch.object(servidor_worker, "criar_fabrica_sessao_dados", return_value=fabrica),
        patch.object(servidor_worker, "ClienteSilo", return_value=storage),
        patch.object(
            projetos_seduc,
            "sincronizar_catalogo_web_fontes",
            side_effect=lambda sessao, stor, cat, **kw: type(
                "R",
                (),
                {
                    "__dict__": {
                        "batch_id": "mock",
                        "total_fontes": len(cat),
                        "novas_versoes": len(cat),
                        "duplicadas_ignoradas": 0,
                        "erros_dlq": 0,
                    }
                },
            )(),
        ),
    ):
        res_worker = servidor_worker._executar_etapa("sincronizar-projetos")
        assert res_worker["etapa"] == "sincronizar-projetos"
        assert res_worker["projetos_gold"]["total"] == len(CATALOGO_PROJETOS_SEDUC)

    with (
        patch("engenharia_dados.cli.carregar_configuracao_dados", return_value=cfg),
        patch("engenharia_dados.cli.criar_engine_dados", return_value=engine),
        patch("engenharia_dados.cli.criar_tabelas_dados"),
        patch("engenharia_dados.cli.criar_fabrica_sessao_dados", return_value=fabrica),
        patch("engenharia_dados.cli.ClienteSilo", return_value=storage),
    ):
        codigo = cli_main(["sincronizar-projetos", "--apenas-gold"])
        assert codigo == 0

    engine.dispose()


def test_extracao_remove_nul_e_dlq_faz_rollback_em_erro_de_banco(tmp_path: Path) -> None:
    from engenharia_dados.banco.modelos_dados import RegistroDLQ
    from engenharia_dados.catalogo.acervo_seduc_web import sincronizar_catalogo_web_fontes

    res = extrair_conteudo_multiformato(
        "com_nul.txt",
        b"Texto valido\x00 com byte nulo\x00 no meio",
        "texto",
    )
    assert "\x00" not in res.texto_consolidado
    assert all("\x00" not in el.conteudo_texto for el in res.elementos)

    engine = _criar_engine_memoria()
    fabrica = criar_fabrica_sessao_dados(engine)
    cfg = ConfiguracaoDados(url_banco="sqlite:///:memory:")
    storage = _StorageTeste(tmp_path / "silo", cfg)
    storage.garantir_buckets()

    mini_catalogo = [
        {
            "codigo": "WEB_TEST_FAIL",
            "titulo": "Fonte com erro de banco",
            "orgao": "SEDUC-MT",
            "tipo": "Portal",
            "servicos": ["OUTROS"],
            "url": "https://exemplo.invalid/falha",
            "finalidade": "Teste DLQ",
        },
        {
            "codigo": "WEB_TEST_OK",
            "titulo": "Fonte valida apos falha",
            "orgao": "SEDUC-MT",
            "tipo": "Portal",
            "servicos": ["OUTROS"],
            "url": "https://exemplo.invalid/ok",
            "finalidade": "Teste continuidade",
        },
    ]

    with (
        patch(
            "engenharia_dados.catalogo.acervo_seduc_web._baixar_fonte_web",
            return_value=(b"<html><body><h1>Teste</h1><p>Conteudo</p></body></html>", "text/html", "html"),
        ),
        patch(
            "engenharia_dados.banco.repositorios_dados.RepositorioAcervoEstruturado.salvar_elementos_idempotente",
            side_effect=[RuntimeError("Erro simulado de persistencia apos flush"), 2],
        ),
    ):
        with fabrica() as sessao:
            resumo = sincronizar_catalogo_web_fontes(
                sessao,
                storage,
                mini_catalogo,
                pipeline_nome="teste_dlq_rollback",
                config=cfg,
            )
            assert resumo.erros_dlq == 1
            assert resumo.novas_versoes == 1
            dlqs = list(sessao.scalars(select(RegistroDLQ)).all())
            assert len(dlqs) == 1
            assert dlqs[0].fonte == "WEB_TEST_FAIL"

    engine.dispose()
