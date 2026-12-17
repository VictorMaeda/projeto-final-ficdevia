import re
import time
from urllib.parse import urlsplit

from starlette.datastructures import Headers
from starlette.formparsers import MultiPartException
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send


LIMITES_POST = {
    "/api/auth/login": ("login", 10, 60),
    "/api/auth/demo": ("login", 10, 60),
    "/api/auth/cadastro": ("cadastro", 5, 300),
    "/api/chat/mensagens": ("chat", 20, 60),
    "/api/acervo": ("upload", 12, 60),
}
_ROTA_ANEXOS = re.compile(r"/api/solicitacoes/[^/]+/anexos")


def _origem(url: str) -> tuple[str, str, int] | None:
    try:
        partes = urlsplit(url)
        if partes.scheme in {"https", "http"} and partes.hostname and partes.username is None:
            return partes.scheme, partes.hostname, partes.port or (443 if partes.scheme == "https" else 80)
    except ValueError:
        pass
    return None


def origem_permitida(headers, destino: str, *, producao: bool) -> bool:
    contexto = headers.get("sec-fetch-site")
    if contexto in {"cross-site", "same-site"}:
        return False
    if "origin" in headers:
        origem = headers["origin"]
        try:
            partes = urlsplit(origem)
        except ValueError:
            return False
        if partes.path or partes.query or partes.fragment:
            return False
    else:
        origem = headers.get("referer")
    if origem is not None:
        orig = _origem(origem)
        dest = _origem(destino)
        if orig is None or dest is None:
            return False
        if orig == dest:
            return True
        # Atrás de proxy reverso TLS (Caddy), o backend pode receber http:// enquanto o navegador envia Origin https://.
        return producao and orig[0] == "https" and orig[1] == dest[1]
    return contexto == "same-origin" or (not producao and contexto is None)


def limite_post(path: str) -> tuple[str, int, int] | None:
    path = path.rstrip("/")
    if _ROTA_ANEXOS.fullmatch(path):
        return LIMITES_POST["/api/acervo"]
    return LIMITES_POST.get(path)


class LimitadorRequisicoes:
    """Janela fixa por IP e grupo de rotas, com mem?ria limitada por processo."""

    def __init__(self) -> None:
        self.janelas: dict[tuple[str, str], tuple[int, float]] = {}
        self.proxima_limpeza = 0.0

    def verificar(self, ip: str, regra: tuple[str, int, int]) -> int:
        grupo, limite, segundos = regra
        agora = time.monotonic()
        if agora >= self.proxima_limpeza:
            self.janelas = {chave: janela for chave, janela in self.janelas.items() if janela[1] > agora}
            self.proxima_limpeza = agora + 15
        chave = (ip, grupo)
        usadas, expira = self.janelas.get(chave, (0, 0))
        if agora >= expira:
            if chave not in self.janelas and len(self.janelas) >= 20_000:
                return 15
            usadas, expira = 0, agora + segundos
        if usadas >= limite:
            return max(1, int(expira - agora) + 1)
        self.janelas[chave] = (usadas + 1, expira)
        return 0


class LimitarCorpoUpload:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        regra = limite_post(scope["path"]) if scope["type"] == "http" and scope["method"] == "POST" else None
        if regra is None or regra[0] != "upload":
            await self.app(scope, receive, send)
            return

        limite = 100 * 1024 * 1024
        resposta = JSONResponse(
            {"error": "Envie até 100 MiB por requisição.", "fields": {}}, status_code=413,
        )
        headers = Headers(scope=scope)
        tamanho = headers.get("content-length", "")
        if tamanho.isascii() and tamanho.isdecimal() and int(tamanho) > limite:
            await resposta(scope, receive, send)
            return
        if headers.get("content-type", "").split(";", 1)[0].lower() != "multipart/form-data":
            await self.app(scope, receive, send)
            return

        recebido = 0
        excedeu = False

        async def receber():
            nonlocal recebido, excedeu
            evento = await receive()
            recebido += len(evento.get("body", b""))
            if recebido > limite:
                excedeu = True
                # O parser fecha os arquivos temporários ao receber esta exceção.
                raise MultiPartException("Limite do upload excedido.")
            return evento

        async def enviar(evento):
            if not excedeu:
                await send(evento)

        await self.app(scope, receber, enviar)
        if excedeu:
            await resposta(scope, receive, send)
