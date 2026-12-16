# Servidor HTTP interno no container spark-master para acionamento sincrono pelo Worker/Apache Hop
import hmac
import json
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

from engenharia_dados.banco.conexao_dados import (
    abrir_sessao_dados,
    criar_engine_dados,
    criar_fabrica_sessao_dados,
    criar_tabelas_dados,
)
from engenharia_dados.configuracao_dados import carregar_configuracao_dados
from engenharia_dados.pipelines.spark.job_censo_escolar_mt import executar_job_censo_spark
from engenharia_dados.pipelines.spark.job_fnde_seduc import executar_job_fnde_spark
from engenharia_dados.pipelines.spark.job_orcamento_seduc import executar_job_orcamento_spark
from engenharia_dados.storage.silo_cliente import ClienteSilo


def _resolver_mais_recente_bronze(prefixo: str, sufixo: str) -> str:
    config = carregar_configuracao_dados()
    silo = ClienteSilo(config)
    objetos: list[dict[str, Any]] = []
    paginador = silo._s3.get_paginator("list_objects_v2")
    for pagina in paginador.paginate(Bucket=config.bucket_bronze, Prefix=prefixo):
        for item in pagina.get("Contents", []):
            if str(item.get("Key", "")).endswith(sufixo):
                objetos.append(item)
    if not objetos:
        raise FileNotFoundError(
            f"Nenhum arquivo '*{sufixo}' encontrado em s3a://{config.bucket_bronze}/{prefixo}."
        )
    mais_recente = max(objetos, key=lambda o: o["LastModified"])
    return f"s3a://{config.bucket_bronze}/{mais_recente['Key']}"


def _executar_job_spark(nome_job: str, payload: dict[str, Any]) -> dict[str, Any]:
    config = carregar_configuracao_dados()
    engine = criar_engine_dados()
    criar_tabelas_dados(engine)
    fabrica = criar_fabrica_sessao_dados(engine)

    if nome_job == "orcamento":
        entrada = payload.get("caminho_csv") or _resolver_mais_recente_bronze(
            "orcamento/", "convenios_seduc_normalizado.csv"
        )
        delta_silver = payload.get("delta_silver") or f"s3a://{config.bucket_silver}/orcamento_seduc"
        with abrir_sessao_dados(fabrica) as sessao:
            return executar_job_orcamento_spark(
                entrada,
                delta_silver,
                sessao,
                fonte_origem="ckan_mt_convenios",
            )

    if nome_job == "censo-inep":
        try:
            entrada = payload.get("caminho_csv") or _resolver_mais_recente_bronze(
                "inep/2025/", "censo_escolar_2025_mt_estadual.csv"
            )
        except FileNotFoundError as exc:
            return {"status": "ignorado", "motivo": str(exc)}
        delta_silver = payload.get("delta_silver") or f"s3a://{config.bucket_silver}/inep_censo_mt"
        with abrir_sessao_dados(fabrica) as sessao:
            return executar_job_censo_spark(entrada, delta_silver, sessao)

    if nome_job == "fnde":
        with abrir_sessao_dados(fabrica) as sessao:
            return executar_job_fnde_spark(sessao, config=config)

    raise KeyError(f"Job Spark desconhecido: '{nome_job}'.")


class HandlerSparkRunner(BaseHTTPRequestHandler):
    def _responder(self, codigo: int, dados: dict[str, Any]) -> None:
        corpo = json.dumps(dados, ensure_ascii=False, default=str).encode("utf-8")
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
            self._responder(405, {"erro": "Use POST para acionar jobs Spark."})
            return
        self._responder(404, {"erro": "Rota nao encontrada"})

    def do_POST(self) -> None:
        if not self.path.startswith("/executar/"):
            self._responder(404, {"erro": "Rota nao encontrada"})
            return
        if not self._autenticado():
            self._responder(401, {"erro": "Token de autenticacao do runner Spark invalido ou ausente."})
            return
        tamanho = int(self.headers.get("Content-Length", "0") or 0)
        payload: dict[str, Any] = {}
        if tamanho > 0:
            bruto = self.rfile.read(tamanho)
            try:
                payload = json.loads(bruto.decode("utf-8"))
            except json.JSONDecodeError:
                payload = {}
        self._executar_requisicao(payload)

    def _executar_requisicao(self, payload: dict[str, Any]) -> None:
        nome_job = self.path.removeprefix("/executar/").strip("/")
        try:
            self._responder(200, _executar_job_spark(nome_job, payload))
        except KeyError as exc:
            self._responder(404, {"erro": str(exc)})
        except Exception as exc:
            self._responder(500, {"erro": str(exc)})


def main() -> None:
    bind_host = os.environ.get("WORKER_BIND_HOST", "0.0.0.0")
    servidor = ThreadingHTTPServer((bind_host, 8091), HandlerSparkRunner)
    print(f"Runner Spark HTTP ouvindo em {bind_host}:8091")
    servidor.serve_forever()


if __name__ == "__main__":
    main()
