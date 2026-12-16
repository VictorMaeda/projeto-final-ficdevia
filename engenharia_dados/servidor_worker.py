# Servidor HTTP interno leve para acionamento de etapas pelo Apache Hop (sem acoplamento de socket Docker)
import hmac
import json
import os
import traceback
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

from sqlalchemy import select

from backend.banco.modelos import Solicitacao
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
from engenharia_dados.extracao.estruturador_solicitacao import ProcessadorSolicitacaoDados
from engenharia_dados.pipelines.coleta.coletor_fnde import (
    coletar_fnde_seduc_mt,
    coletar_transfers_fnde_seduc,
)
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
from engenharia_dados.storage.silo_cliente import ClienteSilo

SPARK_RUNNER_URL = "http://spark-master:8091"


def _resolver_acervo_dir() -> Path:
    return Path("/acervo") if Path("/acervo/MANIFEST.json").exists() else Path("../../acervo")


def _acionar_spark(nome_job: str, payload: dict[str, Any] | None = None) -> dict[str, Any]:
    import httpx

    headers: dict[str, str] = {}
    token = os.environ.get("WORKER_AUTH_TOKEN", "").strip()
    if token:
        headers["X-Worker-Token"] = token

    resp = httpx.post(
        f"{SPARK_RUNNER_URL}/executar/{nome_job}",
        json=payload or {},
        headers=headers,
        timeout=600.0,
    )
    resp.raise_for_status()
    return dict(resp.json())


def _executar_etapa(etapa: str) -> dict[str, Any]:
    config = carregar_configuracao_dados()
    engine = criar_engine_dados()
    criar_tabelas_dados(engine)
    fabrica = criar_fabrica_sessao_dados(engine)
    storage = ClienteSilo(config)

    if etapa == "preparar-ambiente":
        storage.garantir_buckets()
        with abrir_sessao_dados(fabrica) as sessao:
            servicos = semear_dim_servico_seduc(sessao)
        return {"etapa": etapa, "servicos_seduc": servicos}

    if etapa == "sincronizar-acervo":
        storage.garantir_buckets()
        with abrir_sessao_dados(fabrica) as sessao:
            res_web = sincronizar_acervo_web_seduc(sessao, storage, config=config)
            saida_acervo: dict[str, Any] = {
                "etapa": etapa,
                "acervo_web": res_web.__dict__,
            }
            acervo_dir = _resolver_acervo_dir()
            if (acervo_dir / "MANIFEST.json").exists():
                res_local = sincronizar_acervo_local(sessao, storage, acervo_dir, config=config)
                saida_acervo["acervo_local"] = res_local.__dict__
        return saida_acervo

    if etapa == "sincronizar-projetos":
        storage.garantir_buckets()
        with abrir_sessao_dados(fabrica) as sessao:
            res_proj = sincronizar_projetos_seduc(sessao, storage, config=config)
        return {"etapa": etapa, **res_proj}

    if etapa == "coletar-fontes-abertas":
        storage.garantir_buckets()
        with abrir_sessao_dados(fabrica) as sessao:
            saida: dict[str, Any] = {
                "ckan": coletar_ckan_mt(sessao, storage, config=config),
                "pncp": coletar_pncp_seduc(sessao, storage, config=config),
            }
            try:
                saida["agenda"] = coletar_agenda_secretario(sessao, storage, config=config)
            except Exception as exc:
                saida["agenda_erro"] = str(exc)
        return {"etapa": etapa, **saida}

    if etapa == "popular-dres":
        with abrir_sessao_dados(fabrica) as sessao:
            res = popular_dim_dre(sessao, _resolver_acervo_dir())
        return {"etapa": etapa, **res}

    if etapa == "coletar-inep-e-convenios":
        storage.garantir_buckets()
        conv = preparar_convenios_ckan_para_spark(storage, config=config)
        try:
            with abrir_sessao_dados(fabrica) as sessao:
                inep = baixar_e_extrair_inep_2025(
                    sessao, storage, Path("/tmp/inep_2025"), config=config
                )
        except Exception as exc:
            inep = {"status": "erro_externo", "erro": f"{type(exc).__name__}: {exc}"}
        return {"etapa": etapa, "convenios": conv, "inep": inep}

    if etapa == "coletar-fnde-seduc":
        storage.garantir_buckets()
        with abrir_sessao_dados(fabrica) as sessao:
            res = coletar_fnde_seduc_mt(
                sessao, storage, incluir_apis=False, persistir_gold=False, config=config
            )
            apis = coletar_transfers_fnde_seduc(sessao, storage, persistir_gold=True, config=config)
        return {"etapa": etapa, **res, "apis": apis}

    if etapa in ("coletar-fnde-fundeb", "coletar-fnde-repasses", "coletar-fnde-siope"):
        grupo = etapa.removeprefix("coletar-fnde-")
        storage.garantir_buckets()
        with abrir_sessao_dados(fabrica) as sessao:
            res = coletar_fnde_seduc_mt(
                sessao,
                storage,
                grupos=(grupo,),
                incluir_apis=False,
                persistir_gold=False,
                config=config,
            )
        return {"etapa": etapa, **res}

    if etapa == "coletar-fnde-apis":
        storage.garantir_buckets()
        with abrir_sessao_dados(fabrica) as sessao:
            res = coletar_transfers_fnde_seduc(sessao, storage, persistir_gold=True, config=config)
        return {"etapa": etapa, **res}

    if etapa == "spark-orcamento":
        return {"etapa": etapa, **_acionar_spark("orcamento")}

    if etapa == "spark-censo-inep":
        return {"etapa": etapa, **_acionar_spark("censo-inep")}

    if etapa == "spark-fnde":
        return {"etapa": etapa, **_acionar_spark("fnde")}

    if etapa == "processar-solicitacoes":
        storage.garantir_buckets()
        with abrir_sessao_dados(fabrica) as sessao:
            pendentes = list(
                sessao.scalars(
                    select(Solicitacao).where(Solicitacao.situacao == "recebida")
                ).all()
            )
            proc = ProcessadorSolicitacaoDados(sessao, storage, config=config)
            processadas = 0
            for sol in pendentes:
                proc.processar_solicitacao(sol)
                processadas += 1
        return {"etapa": etapa, "processadas": processadas}

    if etapa == "seed-demonstracao":
        storage.garantir_buckets()
        with abrir_sessao_dados(fabrica) as sessao:
            res = executar_seed_ficticio_operacional(sessao, storage, config=config)
        return {"etapa": etapa, **res}

    if etapa == "consolidar-gold":
        with abrir_sessao_dados(fabrica) as sessao:
            res = consolidar_metricas_solicitacoes(sessao)
        return {"etapa": etapa, **res}

    raise KeyError(f"Etapa desconhecida: '{etapa}'.")


class HandlerWorkerDados(BaseHTTPRequestHandler):
    def _responder(self, codigo: int, payload: dict[str, Any]) -> None:
        corpo = json.dumps(payload, ensure_ascii=False, default=str).encode("utf-8")
        self.send_response(codigo)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(corpo)))
        self.end_headers()
        self.wfile.write(corpo)

    def _autenticado(self) -> bool:
        esperado = os.environ.get("WORKER_AUTH_TOKEN", "").strip()
        if not esperado:
            return True
        recebido = (self.headers.get("X-Worker-Token") or "").strip()
        if not recebido:
            auth = (self.headers.get("Authorization") or "").strip()
            if auth.lower().startswith("bearer "):
                recebido = auth[7:].strip()
        return bool(recebido) and hmac.compare_digest(recebido, esperado)

    def do_GET(self) -> None:
        if self.path == "/health":
            self._responder(200, {"status": "ok"})
            return
        if self.path.startswith("/executar/"):
            self._responder(405, {"erro": "Use POST para acionar execucoes do worker."})
            return
        self._responder(404, {"erro": "Rota nao encontrada"})

    def do_POST(self) -> None:
        if not self.path.startswith("/executar/"):
            self._responder(404, {"erro": "Rota nao encontrada"})
            return
        if not self._autenticado():
            self._responder(401, {"erro": "Token de autenticacao do worker invalido ou ausente."})
            return
        etapa = self.path.removeprefix("/executar/").strip("/")
        try:
            self._responder(200, _executar_etapa(etapa))
        except KeyError as exc:
            self._responder(404, {"erro": str(exc)})
        except Exception as exc:
            traceback.print_exc()
            self._responder(500, {"erro": f"{type(exc).__name__}: {exc}"})


def main() -> None:
    bind_host = os.environ.get("WORKER_BIND_HOST", "0.0.0.0")
    servidor = ThreadingHTTPServer((bind_host, 8090), HandlerWorkerDados)
    print(f"Worker de Engenharia de Dados ouvindo em {bind_host}:8090")
    servidor.serve_forever()


if __name__ == "__main__":
    main()
