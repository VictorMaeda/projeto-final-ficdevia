# contrato base do dicionario de resposta e da resposta publica
from datetime import datetime
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, Field, model_validator

from backend.dominio.seduc.servicos import CodigoServico
from backend.esquemas.solicitacao import SituacaoSolicitacao

VERSAO_ESQUEMA_RESPOSTA = "1.0.0"


class DecisaoRevisao(StrEnum):
    APROVADA = "aprovada"
    REPROVADA = "reprovada"
    CORRECAO = "correcao"


class DadosRevisao(BaseModel):
    decisao: DecisaoRevisao
    revisor_id: str = Field(..., min_length=1)
    revisor_nome: str | None = Field(default=None)
    data_revisao: datetime
    justificativa: str | None = Field(default=None)
    versao_revisada: int = Field(..., ge=1)


class DicionarioResposta(BaseModel):
    versao_esquema: str = Field(default=VERSAO_ESQUEMA_RESPOSTA)
    protocolo: str = Field(..., min_length=3)
    categoria: CodigoServico = Field(default=CodigoServico.OUTROS)
    dados_extraidos: dict[str, Any] = Field(default_factory=dict)
    verificacoes: list[dict[str, Any]] = Field(default_factory=list)
    fontes: list[dict[str, Any]] = Field(default_factory=list)
    pendencias: list[str] = Field(default_factory=list)
    resultado_proposto: str | None = Field(default=None)
    minuta_resposta: str | None = Field(default=None)
    resposta_publica: str | None = Field(default=None)
    versao: int = Field(default=1, ge=1)
    situacao: SituacaoSolicitacao = Field(default=SituacaoSolicitacao.AGUARDANDO_REVISAO)
    revisao: DadosRevisao | None = Field(default=None)
    observacoes_internas: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def conferir_aprovacao(self) -> "DicionarioResposta":
        texto_publico = (self.resposta_publica or self.minuta_resposta or "").strip()
        if self.situacao in (SituacaoSolicitacao.APROVADA, SituacaoSolicitacao.RESPONDIDA):
            if self.revisao is None:
                raise ValueError("A aprovação ou a publicação da resposta exige revisão humana.")
            if self.revisao.decisao != DecisaoRevisao.APROVADA:
                raise ValueError("A revisão precisa registrar uma decisão de aprovação.")
            if self.revisao.versao_revisada != self.versao:
                raise ValueError("A versão alterada precisa passar por nova revisão.")
            if not texto_publico:
                raise ValueError("Falta preencher o texto da minuta_resposta / resposta_publica.")
            self.resposta_publica = texto_publico
            if not self.minuta_resposta or not self.minuta_resposta.strip():
                self.minuta_resposta = texto_publico
        return self

    def pode_publicar(self) -> bool:
        texto_publico = (self.resposta_publica or self.minuta_resposta or "").strip()
        return (
            self.situacao in (SituacaoSolicitacao.APROVADA, SituacaoSolicitacao.RESPONDIDA)
            and self.revisao is not None
            and self.revisao.decisao == DecisaoRevisao.APROVADA
            and self.revisao.versao_revisada == self.versao
            and bool(texto_publico)
        )


_CAMPOS_PUBLICOS_FONTE = ("id", "title", "titulo", "url", "origem", "tipo", "secao", "pagina", "versao")


def sanitizar_fontes_publicas(fontes: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Remove metadados internos (URIs Silo, hashes e flags de PII) antes de expor ao cidadao."""
    seguras: list[dict[str, Any]] = []
    for item in fontes:
        if not isinstance(item, dict):
            continue
        limpa: dict[str, Any] = {}
        for chave in _CAMPOS_PUBLICOS_FONTE:
            valor = item.get(chave)
            if valor is None or valor == "":
                continue
            if chave == "url":
                url_str = str(valor).strip()
                if not url_str.startswith(("https://", "http://", "/api/acervo/", "#/")):
                    continue
                limpa["url"] = url_str
            else:
                limpa[chave] = valor
        if "titulo" not in limpa and "title" not in limpa and item.get("nome_arquivo"):
            limpa["titulo"] = str(item["nome_arquivo"])
        if limpa:
            seguras.append(limpa)
    return seguras


class RespostaPublica(BaseModel):
    protocolo: str
    categoria: CodigoServico
    situacao: SituacaoSolicitacao
    versao_aprovada: int = Field(..., ge=1)
    resultado: str | None = None
    resposta_final: str
    pendencias: list[str] = Field(default_factory=list)
    fontes: list[dict[str, Any]] = Field(default_factory=list)
    aprovada_em: datetime

    @classmethod
    def montar_do_dicionario(cls, dicionario: DicionarioResposta) -> "RespostaPublica":
        if not dicionario.pode_publicar():
            raise ValueError("A resposta so pode ir para o cidadao depois de aprovada.")
        assert dicionario.revisao is not None
        texto_final = (dicionario.resposta_publica or dicionario.minuta_resposta or "").strip()
        return cls(
            protocolo=dicionario.protocolo,
            categoria=dicionario.categoria,
            situacao=dicionario.situacao,
            versao_aprovada=dicionario.versao,
            resultado=dicionario.resultado_proposto,
            resposta_final=texto_final,
            pendencias=list(dicionario.pendencias),
            fontes=sanitizar_fontes_publicas(dicionario.fontes),
            aprovada_em=dicionario.revisao.data_revisao,
        )
