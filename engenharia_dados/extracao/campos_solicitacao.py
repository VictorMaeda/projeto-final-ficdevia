"""Campos de atendimento com referência à evidência e validação de propostas."""

import json
import re
import unicodedata
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from backend.dominio.seduc import CodigoServico


class CamposSolicitacao(BaseModel):
    model_config = ConfigDict(extra="ignore")
    municipio: str | None = Field(default=None, max_length=300)
    escola_citada: str | None = Field(default=None, max_length=300)
    etapa_ensino: str | None = Field(default=None, max_length=300)
    documentos_mencionados: list[str] = Field(default_factory=list, max_length=50)
    servico_identificado: CodigoServico | None = None


def normalizar(texto: str) -> str:
    return " ".join(
        "".join(
            c
            for c in unicodedata.normalize("NFKD", texto.casefold())
            if not unicodedata.combining(c)
        ).split()
    )


ALIASES = {
    "municipio": "municipio",
    "escola": "escola_citada",
    "escola_citada": "escola_citada",
    "escola_origem": "escola_citada",
    "etapa": "etapa_ensino",
    "etapa_ensino": "etapa_ensino",
    "documento": "documentos_mencionados",
    "documentos": "documentos_mencionados",
    "documentos_mencionados": "documentos_mencionados",
}


def extrair_campos(fontes: list[dict[str, Any]], proposta: dict[str, Any] | None = None):
    """Retorna campos, verificações e conflitos; anexos arbitrários não preenchem campos.

    Valores extraídos pelo modelo precisam aparecer literalmente em um trecho de
    origem. A categoria sugerida fica separada da categoria autorizada do pedido.
    """
    valores: dict[str, list[tuple[str, dict]]] = {}

    def registrar(campo, valor, origem):
        if campo == "documentos_mencionados" and isinstance(valor, list):
            for item in valor:
                registrar(campo, item, origem)
        elif isinstance(valor, str) and valor.strip():
            valores.setdefault(campo, []).append((valor.strip()[:300], origem))

    def ler_objeto(objeto, origem):
        if isinstance(objeto, dict):
            for chave, valor in objeto.items():
                campo = ALIASES.get(normalizar(str(chave)).replace(" ", "_"))
                if campo:
                    registrar(campo, valor, origem)
                elif isinstance(valor, (dict, list)):
                    ler_objeto(valor, origem)
        elif isinstance(objeto, list):
            for item in objeto:
                ler_objeto(item, origem)

    for origem in fontes:
        if "registro" in origem:
            # O resumo "campo=valor | campo=valor" perde os limites das células.
            ler_objeto(origem["registro"], origem)
            continue
        texto = origem["texto"]
        try:
            ler_objeto(json.loads(texto), origem)
        except (json.JSONDecodeError, TypeError):
            for linha in texto.splitlines():
                partes = re.split(r"\s*[:=]\s*", linha, maxsplit=1)
                if len(partes) == 2:
                    campo = ALIASES.get(normalizar(partes[0]).replace(" ", "_"))
                    if campo:
                        registrar(campo, partes[1], origem)
    proposta_limpa = dict(proposta or {})
    srv = proposta_limpa.get("servico_identificado")
    if srv is not None and str(srv) not in {c.value for c in CodigoServico}:
        proposta_limpa.pop("servico_identificado", None)
    try:
        sugerida = CamposSolicitacao.model_validate(proposta_limpa)
    except ValidationError:
        sugerida = CamposSolicitacao()
    for campo, valor in sugerida.model_dump(exclude_none=True).items():
        if campo == "servico_identificado":
            continue
        for item in valor if isinstance(valor, list) else [valor]:
            if not item:
                continue
            origem = next((f for f in fontes if normalizar(item) in normalizar(f["texto"])), None)
            if origem:
                registrar(campo, item, origem)

    campos, verificacoes, conflitos = {}, [], []
    for campo, ocorrencias in valores.items():
        distintos = {normalizar(valor): valor for valor, _ in ocorrencias}
        if campo != "documentos_mencionados" and len(distintos) > 1:
            conflitos.append(f"Valores divergentes nas fontes para '{campo}'.")
        else:
            campos[campo] = (
                list(distintos.values())
                if campo == "documentos_mencionados"
                else next(iter(distintos.values()))
            )
        for valor, origem in ocorrencias:
            verificacoes.append(
                {
                    "regra": "campo_com_evidencia",
                    "campo": campo,
                    "valor": valor,
                    "status": "inconsistente" if campo not in campos else "extraido",
                    "origem": {chave: item for chave, item in origem.items() if chave not in {"texto", "registro"}},
                }
            )
    if sugerida.servico_identificado:
        campos["servico_identificado"] = sugerida.servico_identificado.value
    return (
        CamposSolicitacao.model_validate(campos).model_dump(mode="json", exclude_none=True),
        verificacoes,
        conflitos,
    )
