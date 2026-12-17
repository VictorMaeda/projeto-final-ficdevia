"""Serviço puro para gerar texto de minuta a partir de indicadores calculados."""

from __future__ import annotations

import re
from decimal import Decimal, InvalidOperation
from typing import Protocol

from engenharia_dados.identidade.serializacao_canonica import canonical_json_bytes

from .contratos_indicadores import (
    EstadoIndicadores,
    MinutaGerencial,
    ProvedorMinutaEstruturada,
    RespostaMinutaEstruturada,
    SnapshotIndicadores,
)


class ProvedorTexto(Protocol):
    def gerar(self, instrucao: str) -> str:
        """Gera texto sem conhecer os contratos de indicadores."""
        ...


_NUMERO = re.compile(
    r"(?<![\w])[-+]?(?:\d{1,3}(?:[.,]\d{3})+(?:[.,]\d+)?|\d+(?:[.,]\d+)?)(?:\s*%)?"
)


def _formas_numero(valor: str) -> set[Decimal]:
    percentual = valor.rstrip().endswith("%")
    limpo = valor.rstrip().removesuffix("%").replace(" ", "")
    formas = {limpo}
    if "," in limpo and "." in limpo:
        separador_decimal = "," if limpo.rfind(",") > limpo.rfind(".") else "."
        separador_milhar = "." if separador_decimal == "," else ","
        formas.add(limpo.replace(separador_milhar, "").replace(separador_decimal, "."))
    elif "," in limpo:
        formas.add(limpo.replace(".", "").replace(",", "."))
        if len(limpo.rsplit(",", 1)[-1]) == 3:
            formas.add(limpo.replace(",", ""))
    elif "." in limpo:
        formas.add(limpo.replace(",", "").replace(".", "."))
        if len(limpo.rsplit(".", 1)[-1]) == 3:
            formas.add(limpo.replace(".", ""))
    resultado: set[Decimal] = set()
    for forma in formas:
        try:
            numero = Decimal(forma)
        except InvalidOperation:
            continue
        resultado.add(numero)
        if percentual:
            resultado.add(numero / Decimal(100))
    return resultado


def _numeros_snapshot(snapshot: SnapshotIndicadores) -> set[Decimal]:
    numeros: set[Decimal] = set()

    def visitar(valor):
        if isinstance(valor, bool) or valor is None:
            return
        if isinstance(valor, (int, float)):
            try:
                numero = Decimal(str(valor))
            except InvalidOperation:
                return
            numeros.add(numero)
            numeros.add(numero * Decimal(100))
        elif isinstance(valor, str):
            data = re.fullmatch(r"(\d{4})-(\d{2})-(\d{2})", valor)
            if data:
                numeros.update(Decimal(parte) for parte in data.groups())
        elif isinstance(valor, dict):
            for item in valor.values():
                visitar(item)
        elif isinstance(valor, (list, tuple)):
            for item in valor:
                visitar(item)

    visitar(snapshot.indicadores)
    visitar(snapshot.denominadores)
    for data in (snapshot.periodo.inicio, snapshot.periodo.fim):
        numeros.update((Decimal(data.year), Decimal(data.month), Decimal(data.day)))
    return numeros


def _narrativa_exige_revisao(
    snapshot: SnapshotIndicadores, texto: str, limitacoes: tuple[str, ...] = ()
) -> bool:
    """Verifica números de forma determinística; não valida tendências ou causalidade.

    Números em limitações só são aceitos quando também têm respaldo no snapshot.
    Casos ambíguos permanecem marcados para revisão humana.
    """
    numeros_snapshot = _numeros_snapshot(snapshot)
    numeros_limitacoes_com_respaldo: set[Decimal] = set()
    for limitacao in limitacoes:
        for token in _NUMERO.findall(limitacao):
            numeros_limitacoes_com_respaldo.update(_formas_numero(token) & numeros_snapshot)
    permitidos = numeros_snapshot | numeros_limitacoes_com_respaldo
    return any(not (_formas_numero(token) & permitidos) for token in _NUMERO.findall(texto))


def _json_snapshot(snapshot: SnapshotIndicadores, limitacoes: tuple[str, ...]) -> str:
    dados = {
        "periodo": {"inicio": snapshot.periodo.inicio.isoformat(), "fim": snapshot.periodo.fim.isoformat()},
        "filtros": {
            "categorias": list(snapshot.filtros.categorias),
            "situacoes": list(snapshot.filtros.situacoes),
            "canais_origem": list(snapshot.filtros.canais_origem),
        },
        "versao_dados": snapshot.versao_dados,
        "estado": snapshot.estado.value,
        "motivo": snapshot.motivo,
        "batch_id": snapshot.batch_id,
        "indicadores": snapshot.indicadores,
        "denominadores": snapshot.denominadores,
        "limitacoes": list(limitacoes),
    }
    return canonical_json_bytes(dados).decode("utf-8")


def gerar_minuta_gerencial(
    snapshot: SnapshotIndicadores,
    provedor: ProvedorTexto,
    *,
    limitacoes: tuple[str, ...] = (),
) -> MinutaGerencial:
    """Gera apenas a redação, mantendo cálculo e validação na aplicação."""
    if not isinstance(snapshot, SnapshotIndicadores):
        raise TypeError("snapshot deve ser SnapshotIndicadores")
    if not isinstance(limitacoes, tuple):
        raise TypeError("limitacoes deve ser tupla")
    instrucao = (
        "Redija uma minuta gerencial objetiva usando exclusivamente o snapshot JSON abaixo. "
        "Nao invente numeros, tendencias ou causalidade; preserve as limitacoes "
        "quando o estado estiver ausente. Snapshot: "
        + _json_snapshot(snapshot, limitacoes)
    )
    texto = provedor.gerar(instrucao)
    if not isinstance(texto, str) or not texto.strip():
        raise ValueError("provedor deve retornar texto nao vazio")
    return MinutaGerencial(
        snapshot=snapshot,
        texto=texto,
        limitacoes=limitacoes,
        revisao_necessaria=(
            snapshot.revisao_necessaria
            or snapshot.estado is EstadoIndicadores.AUSENTE
            or _narrativa_exige_revisao(snapshot, texto, limitacoes)
        ),
    )


def gerar_minuta_gerencial_estruturada(
    snapshot: SnapshotIndicadores,
    provedor: ProvedorMinutaEstruturada,
    *,
    limitacoes: tuple[str, ...] = (),
) -> MinutaGerencial:
    """Valida referências estruturadas antes de construir uma minuta textual."""
    if not isinstance(snapshot, SnapshotIndicadores):
        raise TypeError("snapshot deve ser SnapshotIndicadores")
    if not isinstance(limitacoes, tuple):
        raise TypeError("limitacoes deve ser tupla")
    instrucao = (
        "Gere uma minuta e informe indicadores_referenciados usando exclusivamente o snapshot JSON. "
        "Use a comparacao mensal quando estiver disponível para relatar a variação observada, "
        "sem afirmar causalidade. Nao invente numeros ou tendencias. Snapshot: "
        + _json_snapshot(snapshot, limitacoes)
    )
    resposta = provedor.gerar_minuta(instrucao)
    if not isinstance(resposta, RespostaMinutaEstruturada):
        raise TypeError("provedor deve retornar RespostaMinutaEstruturada")
    esperados = snapshot.indicadores
    referenciados = resposta.indicadores_referenciados
    if snapshot.estado is EstadoIndicadores.AUSENTE:
        if referenciados:
            raise ValueError("snapshot ausente nao pode referenciar indicadores")
    elif set(referenciados) != set(esperados):
        raise ValueError("indicadores referenciados devem corresponder ao snapshot")
    for chave, valor in referenciados.items():
        if canonical_json_bytes(valor) != canonical_json_bytes(esperados[chave]):
            raise ValueError(f"indicador divergente: {chave}")
    return MinutaGerencial(
        snapshot=snapshot,
        texto=resposta.texto,
        limitacoes=limitacoes,
        revisao_necessaria=(
            snapshot.revisao_necessaria
            or snapshot.estado is EstadoIndicadores.AUSENTE
            or _narrativa_exige_revisao(snapshot, resposta.texto, limitacoes)
        ),
    )
