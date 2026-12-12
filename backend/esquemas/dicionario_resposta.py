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
                raise ValueError("Precisa ter revisao humana para aprovar ou responder.")
            if self.revisao.decisao != DecisaoRevisao.APROVADA:
                raise ValueError("A decisao da revisao precisa ser aprovada.")
            if self.revisao.versao_revisada != self.versao:
                raise ValueError("A versao alterada precisa passar por nova revisao.")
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
            fontes=list(dicionario.fontes),
            aprovada_em=dicionario.revisao.data_revisao,
        )
