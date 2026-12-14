"""Provedor OpenAI para minutas estruturadas do RF08."""

from __future__ import annotations

import json
from typing import Any

from .contratos_indicadores import RespostaMinutaEstruturada


class ProvedorOpenAIMinuta:
    """Chama chat completions e converte somente a resposta estrutural."""

    def __init__(self, modelo: str, *, cliente: Any) -> None:
        if not isinstance(modelo, str) or not modelo.strip():
            raise ValueError("modelo deve ser texto não vazio")
        if cliente is None:
            raise ValueError("cliente OpenAI deve ser fornecido")
        self.modelo = modelo
        self.cliente = cliente

    def gerar_minuta(self, instrucao: str) -> RespostaMinutaEstruturada:
        if not isinstance(instrucao, str) or not instrucao.strip():
            raise ValueError("instrucao deve ser texto não vazio")
        resposta = self.cliente.chat.completions.create(
            model=self.modelo,
            temperature=0,
            response_format={"type": "json_object"},
            messages=[
                {
                    "role": "system",
                    "content": (
                        "Responda somente JSON com as chaves texto e "
                        "indicadores_referenciados. Não invente indicadores."
                    ),
                },
                {"role": "user", "content": instrucao},
            ],
        )
        try:
            conteudo = resposta.choices[0].message.content
        except (AttributeError, IndexError, TypeError) as exc:
            raise ValueError("resposta OpenAI sem conteúdo estruturado") from exc
        if not isinstance(conteudo, str) or not conteudo.strip():
            raise ValueError("resposta OpenAI vazia")
        try:
            dados = json.loads(conteudo)
        except json.JSONDecodeError as exc:
            raise ValueError("resposta OpenAI não é JSON válido") from exc
        if not isinstance(dados, dict) or set(dados) != {"texto", "indicadores_referenciados"}:
            raise ValueError("JSON deve conter exatamente texto e indicadores_referenciados")
        if not isinstance(dados["indicadores_referenciados"], dict):
            raise TypeError("indicadores_referenciados deve ser objeto JSON")
        return RespostaMinutaEstruturada(
            texto=dados["texto"],
            indicadores_referenciados=dados["indicadores_referenciados"],
        )
