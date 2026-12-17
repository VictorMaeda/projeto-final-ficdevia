from uuid import UUID

import httpx
from fastapi import HTTPException

from backend.configuracao import Configuracao


PAINEIS = {
    "atendimento": "seduc-atendimento-gestor",
    "censo": "seduc-censo-escolar",
    "ideb": "seduc-ideb",
}
ORIGEM_PORTAL_LOCAL = "http://127.0.0.1:8000"


def emitir_token(config: Configuracao, painel: str) -> dict[str, str]:
    slug = PAINEIS.get(painel)
    if slug is None:
        raise HTTPException(404, "Painel não encontrado.")

    origem = config.origem_superset
    local = not config.eh_producao and origem == "http://127.0.0.1:8088"
    if not local:
        if not origem.startswith("https://"):
            raise HTTPException(503, "A URL HTTPS do Superset ainda não foi configurada.")
        return {"publicUrl": f"{origem}/seduc/publico/{painel}?incorporado=1"}

    try:
        with httpx.Client(base_url=origem, timeout=12) as cliente:
            resposta = cliente.get(f"/seduc/guest/{slug}", headers={"Origin": ORIGEM_PORTAL_LOCAL})
            sessao = resposta.raise_for_status().json()
            embed_id = str(UUID(sessao["embedId"]))
            token = sessao["token"]
    except (httpx.HTTPError, KeyError, TypeError, ValueError) as erro:
        raise HTTPException(502, "O Superset não disponibilizou este painel no momento.") from erro

    if not isinstance(token, str) or not token:
        raise HTTPException(502, "O Superset não disponibilizou este painel no momento.")
    return {"embedId": embed_id, "token": token, "supersetDomain": origem}
