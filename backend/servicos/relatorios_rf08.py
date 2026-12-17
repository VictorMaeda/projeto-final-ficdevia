"""Adaptador do portal para geração de minutas gerenciais via RF08.

Converte o snapshot de indicadores calculado pelo portal em `SnapshotIndicadores`
e delega validação e redação a `gerar_minuta_gerencial_estruturada`.
"""

from __future__ import annotations

import json
from calendar import monthrange
from dataclasses import dataclass
from datetime import date, datetime
from typing import Any, Literal
from zoneinfo import ZoneInfo

from openai import OpenAI

from engenharia_dados.relatorios.contratos_indicadores import (
    EstadoIndicadores,
    FiltrosIndicadores,
    MinutaGerencial,
    PeriodoIndicadores,
    ProvedorMinutaEstruturada,
    RespostaMinutaEstruturada,
    SnapshotIndicadores,
)
from engenharia_dados.relatorios.provedor_openai_minuta import ProvedorOpenAIMinuta
from engenharia_dados.relatorios.servico_minuta import gerar_minuta_gerencial_estruturada

VERSAO_PROMPT_RF08 = "seduc-rf08-v1"


@dataclass(frozen=True)
class ResultadoMinutaRF08:
    minuta: MinutaGerencial
    modelo: str | None
    versao_prompt: str
    origem: Literal["openai", "deterministico"]
    fallback_motivo: str | None = None


def construir_snapshot_rf08(
    snapshot_portal: dict[str, Any],
    *,
    periodo_inicio: datetime,
    periodo_fim: datetime,
    filtros: dict[str, str],
) -> tuple[SnapshotIndicadores, tuple[str, ...]]:
    """Converte o dicionário de indicadores do portal para `SnapshotIndicadores` (RF08)."""
    data_inicio = periodo_inicio.astimezone(ZoneInfo("America/Cuiaba")).date()
    data_fim = periodo_fim.astimezone(ZoneInfo("America/Cuiaba")).date()
    if data_fim < data_inicio:
        data_fim = data_inicio

    filtros_rf08 = FiltrosIndicadores(
        categorias=(filtros["categoria"],) if filtros.get("categoria") else (),
        situacoes=(filtros["situacao"],) if filtros.get("situacao") else (),
    )
    versao_dados = str(snapshot_portal.get("data_version", "0"))
    total = int(snapshot_portal.get("total", 0))

    if total == 0:
        snapshot = SnapshotIndicadores(
            periodo=PeriodoIndicadores(inicio=data_inicio, fim=data_fim),
            filtros=filtros_rf08,
            versao_dados=versao_dados,
            indicadores={},
            denominadores={"total_solicitacoes": 0},
            estado=EstadoIndicadores.AUSENTE,
            revisao_necessaria=True,
            motivo="Nenhuma solicitação foi encontrada no período com os filtros informados.",
        )
        return snapshot, ("Não há solicitações registradas no recorte analisado.",)

    indicadores: dict[str, Any] = {
        "total_solicitacoes": total,
        "respondidas": int(snapshot_portal.get("completed", 0)),
        "aguardando_complementacao": int(snapshot_portal.get("pending", 0)),
        "aguardando_revisao": int(snapshot_portal.get("review", 0)),
        "reprovadas_ou_correcao": int(snapshot_portal.get("rejected", 0)),
        "aprovadas": int(snapshot_portal.get("approved", 0)),
        "taxa_conclusao_pct": snapshot_portal.get("completion_rate"),
        "tempo_medio_horas": snapshot_portal.get("average_hours"),
        "satisfacao_media": snapshot_portal.get("satisfaction"),
    }
    volume = snapshot_portal.get("volume", [])
    primeiro_mes = date(data_inicio.year, data_inicio.month, 1)
    ultimo_mes = date(data_fim.year, data_fim.month, 1)
    meses_completos = []
    mes = primeiro_mes
    while mes <= ultimo_mes:
        ultimo_dia = date(mes.year, mes.month, monthrange(mes.year, mes.month)[1])
        if data_inicio <= mes and ultimo_dia <= data_fim:
            meses_completos.append(mes)
        mes = date(mes.year + (mes.month == 12), 1 if mes.month == 12 else mes.month + 1, 1)
    if len(meses_completos) >= 2 and sum(int(item["count"]) for item in volume) == total:
        anterior, atual = meses_completos[-2:]
        totais = [
            sum(int(item["count"]) for item in volume if str(item["label"]).startswith(mes.isoformat()[:7]))
            for mes in (anterior, atual)
        ]
        indicadores["comparacao_mensal"] = {
            "mes_anterior": anterior.isoformat(), "total_anterior": totais[0],
            "mes_atual": atual.isoformat(), "total_atual": totais[1],
        }
    base_tempo = int(snapshot_portal.get("average_hours_count", 0))
    base_avaliacoes = int(snapshot_portal.get("rating_count", 0))
    denominadores: dict[str, Any] = {
        "base_tempo_medio": base_tempo,
        "base_avaliacoes": base_avaliacoes,
    }

    limitacoes: list[str] = []
    if base_tempo == 0:
        limitacoes.append("Sem protocolos respondidos na base para cálculo de tempo médio.")
    if base_avaliacoes == 0:
        limitacoes.append("Sem avaliações registradas no recorte analisado.")

    snapshot = SnapshotIndicadores(
        periodo=PeriodoIndicadores(inicio=data_inicio, fim=data_fim),
        filtros=filtros_rf08,
        versao_dados=versao_dados,
        indicadores=indicadores,
        denominadores=denominadores,
        estado=EstadoIndicadores.COMPLETO,
    )
    return snapshot, tuple(limitacoes)


class ProvedorMinutaDeterministico:
    """Provedor determinístico compatível com `ProvedorMinutaEstruturada` (RF08).

    Lê apenas o snapshot serializado na instrução e produz texto estritamente
    fundamentado nos números fornecidos, sem chamadas externas.
    """

    def gerar_minuta(self, instrucao: str) -> RespostaMinutaEstruturada:
        marcador = "Snapshot: "
        indice = instrucao.find(marcador)
        if indice < 0:
            raise ValueError("instrucao sem snapshot JSON")
        dados = json.loads(instrucao[indice + len(marcador) :])
        estado = dados.get("estado")
        indicadores = dict(dados.get("indicadores") or {})
        denominadores = dict(dados.get("denominadores") or {})

        if estado == EstadoIndicadores.AUSENTE.value:
            texto = "Nenhuma solicitação foi registrada para o recorte analisado."
            return RespostaMinutaEstruturada(texto=texto, indicadores_referenciados={})

        taxa_valor = indicadores.get("taxa_conclusao_pct")
        taxa_txt = f"{taxa_valor}%" if taxa_valor is not None else "sem base de cálculo"
        tempo_valor = indicadores.get("tempo_medio_horas")
        base_tempo = denominadores.get("base_tempo_medio", 0)
        if tempo_valor is not None:
            tempo_txt = (
                f"O tempo médio de resposta foi de {tempo_valor} horas, "
                f"considerando apenas protocolos respondidos ({base_tempo} na base)."
            )
        else:
            tempo_txt = f"O tempo médio considera apenas protocolos respondidos ({base_tempo} na base)."

        satisfacao_valor = indicadores.get("satisfacao_media")
        base_avaliacoes = denominadores.get("base_avaliacoes", 0)
        partes = [
            (
                f"O recorte analisado reúne {indicadores['total_solicitacoes']} solicitações únicas, "
                f"sendo {indicadores['respondidas']} com resposta disponibilizada "
                f"(taxa de conclusão: {taxa_txt})."
            ),
            (
                f"Situação atual: {indicadores['aguardando_complementacao']} aguardando complementação, "
                f"{indicadores['aguardando_revisao']} aguardando revisão e "
                f"{indicadores['reprovadas_ou_correcao']} em correção ou reprovadas."
            ),
            tempo_txt,
        ]
        if satisfacao_valor is not None:
            partes.append(
                f"A satisfação média registrada é {satisfacao_valor} ({base_avaliacoes} avaliações)."
            )
        comparacao = indicadores.get("comparacao_mensal")
        if comparacao:
            anterior = comparacao["total_anterior"]
            atual = comparacao["total_atual"]
            direcao = "aumentou" if atual > anterior else "diminuiu" if atual < anterior else "permaneceu igual"
            partes.append(
                f"Nos dois últimos meses completos do recorte, o volume {direcao}: "
                f"{anterior} solicitações em {comparacao['mes_anterior'][5:7]}/{comparacao['mes_anterior'][:4]} "
                f"e {atual} em {comparacao['mes_atual'][5:7]}/{comparacao['mes_atual'][:4]}."
            )
        return RespostaMinutaEstruturada(
            texto="\n\n".join(partes),
            indicadores_referenciados=indicadores,
        )


def gerar_minuta_portal_rf08(
    snapshot_portal: dict[str, Any],
    *,
    periodo_inicio: datetime,
    periodo_fim: datetime,
    filtros: dict[str, str],
    modelo: str,
    openai_api_key: str = "",
    timeout: float = 25.0,
    provedor_minuta: ProvedorMinutaEstruturada | None = None,
) -> ResultadoMinutaRF08:
    """Executa o serviço estruturado de RF08 com validação estrita dos indicadores."""
    snapshot_rf08, limitacoes = construir_snapshot_rf08(
        snapshot_portal,
        periodo_inicio=periodo_inicio,
        periodo_fim=periodo_fim,
        filtros=filtros,
    )

    chave = openai_api_key.strip()
    if provedor_minuta is not None or chave:
        cliente_criado: OpenAI | None = None
        try:
            if provedor_minuta is not None:
                provedor = provedor_minuta
            else:
                cliente_criado = OpenAI(api_key=chave, timeout=timeout, max_retries=0)
                provedor = ProvedorOpenAIMinuta(modelo, cliente=cliente_criado)
            minuta = gerar_minuta_gerencial_estruturada(
                snapshot_rf08,
                provedor,
                limitacoes=limitacoes,
            )
            return ResultadoMinutaRF08(
                minuta=minuta,
                modelo=modelo,
                versao_prompt=VERSAO_PROMPT_RF08,
                origem="openai",
            )
        except Exception as erro:
            minuta_segura = gerar_minuta_gerencial_estruturada(
                snapshot_rf08,
                ProvedorMinutaDeterministico(),
                limitacoes=limitacoes,
            )
            return ResultadoMinutaRF08(
                minuta=MinutaGerencial(
                    snapshot=minuta_segura.snapshot,
                    texto=minuta_segura.texto,
                    limitacoes=minuta_segura.limitacoes,
                    revisao_necessaria=True,
                ),
                modelo=None,
                versao_prompt=VERSAO_PROMPT_RF08,
                origem="deterministico",
                fallback_motivo=f"{type(erro).__name__}: {erro}",
            )
        finally:
            if cliente_criado is not None:
                cliente_criado.close()

    minuta_det = gerar_minuta_gerencial_estruturada(
        snapshot_rf08,
        ProvedorMinutaDeterministico(),
        limitacoes=limitacoes,
    )
    return ResultadoMinutaRF08(
        minuta=minuta_det,
        modelo=None,
        versao_prompt=VERSAO_PROMPT_RF08,
        origem="deterministico",
    )
