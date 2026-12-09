# esquemas basicos de solicitacao, solicitante e anexo
from enum import StrEnum

from pydantic import BaseModel, Field

from engenharia_dados.dominio.seduc.servicos import CodigoServico


class PerfilUsuario(StrEnum):
    CIDADAO = "cidadao"
    REVISOR = "revisor"
    GESTOR = "gestor"
    SISTEMA = "sistema"


class SituacaoSolicitacao(StrEnum):
    RECEBIDA = "recebida"
    EM_PROCESSAMENTO = "em_processamento"
    AGUARDANDO_COMPLEMENTACAO = "aguardando_complementacao"
    AGUARDANDO_REVISAO = "aguardando_revisao"
    APROVADA = "aprovada"
    REPROVADA = "reprovada"
    EM_CORRECAO = "em_correcao"
    RESPONDIDA = "respondida"
    ERRO_PROCESSAMENTO = "erro_processamento"


class FormatoEntrada(StrEnum):
    TEXTO = "texto"
    AUDIO = "audio"
    PDF_TEXTUAL = "pdf_textual"
    PDF_DIGITALIZADO = "pdf_digitalizado"
    DOCX = "docx"
    JSON = "json"
    XLSX = "xlsx"
    CSV = "csv"
    DESCONHECIDO = "desconhecido"


class NovoSolicitante(BaseModel):
    nome: str = Field(..., min_length=2, max_length=200)
    identificador_externo: str = Field(..., min_length=3, max_length=64)
    email: str | None = Field(default=None, max_length=200)
    telefone: str | None = Field(default=None, max_length=30)
    perfil: PerfilUsuario = Field(default=PerfilUsuario.CIDADAO)


class NovaSolicitacao(BaseModel):
    solicitante_id: int
    texto_solicitacao: str | None = Field(default=None)
    categoria: CodigoServico = Field(default=CodigoServico.OUTROS)
    canal_origem: str = Field(default="web", max_length=50)
    chave_idempotencia: str | None = Field(default=None, max_length=128)


class NovoAnexo(BaseModel):
    nome_original: str = Field(..., min_length=1, max_length=255)
    tipo_mime: str = Field(..., max_length=120)
    formato: FormatoEntrada
    tamanho_bytes: int = Field(..., ge=0)
    sha256: str = Field(..., min_length=64, max_length=64)
    caminho_arquivo: str = Field(..., min_length=1, max_length=500)
