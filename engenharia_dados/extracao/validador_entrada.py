# Validacao de formato, tamanho, integridade e classificacao de entrada multiformato (RF02)
from dataclasses import dataclass
import mimetypes
from pathlib import Path

from backend.esquemas.solicitacao import FormatoEntrada
from engenharia_dados.configuracao_dados import ConfiguracaoDados, carregar_configuracao_dados
from engenharia_dados.storage.silo_cliente import calcular_sha256_bytes

EXTENSOES_SUPORTADAS: dict[str, str] = {
    ".txt": FormatoEntrada.TEXTO.value,
    ".md": FormatoEntrada.TEXTO.value,
    ".mp3": FormatoEntrada.AUDIO.value,
    ".wav": FormatoEntrada.AUDIO.value,
    ".ogg": FormatoEntrada.AUDIO.value,
    ".m4a": FormatoEntrada.AUDIO.value,
    ".webm": FormatoEntrada.AUDIO.value,
    ".pdf": "pdf",
    ".docx": FormatoEntrada.DOCX.value,
    ".json": FormatoEntrada.JSON.value,
    ".xlsx": FormatoEntrada.XLSX.value,
    ".csv": FormatoEntrada.CSV.value,
    ".html": "html",
    ".htm": "html",
}


class ErroValidacaoEntrada(ValueError):
    """Erro de validacao de arquivo/entrada sem interromper o servico."""


@dataclass(frozen=True)
class MetadadosEntradaValidada:
    nome_original: str
    extensao: str
    tipo_mime: str
    formato_detectado: str
    tamanho_bytes: int
    sha256: str


def _pdf_e_textual(conteudo: bytes, min_chars_por_pagina: int) -> bool:
    """Heuristica para diferenciar PDF textual de PDF digitalizado (imagem)."""
    try:
        import pymupdf

        with pymupdf.open(stream=conteudo, filetype="pdf") as doc:
            if doc.page_count == 0:
                raise ErroValidacaoEntrada("Arquivo PDF sem paginas.")
            if doc.page_count <= 3:
                indices = list(range(doc.page_count))
            else:
                indices = sorted({0, 1, 2, doc.page_count // 2, doc.page_count - 1})
            total_chars = sum(len(doc[idx].get_text("text").strip()) for idx in indices)
            return (total_chars / len(indices)) >= min_chars_por_pagina
    except ImportError:
        # Sem PyMuPDF no ambiente minimo, verifica ocorrencia basica de operadores de texto PDF
        return b"/Font" in conteudo and (b"BT" in conteudo or b"Tj" in conteudo)
    except ErroValidacaoEntrada:
        raise
    except Exception as exc:
        raise ErroValidacaoEntrada(f"PDF corrompido ou ilegivel: {exc}") from exc


def validar_entrada_multiformato(
    nome_arquivo: str,
    conteudo: bytes,
    *,
    tipo_mime_informado: str | None = None,
    config: ConfiguracaoDados | None = None,
) -> MetadadosEntradaValidada:
    """Valida formato, tamanho maximo, nao-nulidade e integridade SHA-256 (RF02)."""
    cfg = config or carregar_configuracao_dados()

    if not conteudo:
        raise ErroValidacaoEntrada(f"Arquivo '{nome_arquivo}' esta vazio (0 bytes).")

    max_bytes = cfg.extraction_max_file_mb * 1024 * 1024
    if len(conteudo) > max_bytes:
        raise ErroValidacaoEntrada(
            f"Arquivo '{nome_arquivo}' excede o limite de {cfg.extraction_max_file_mb} MB."
        )

    extensao = Path(nome_arquivo).suffix.lower()
    if extensao not in EXTENSOES_SUPORTADAS:
        raise ErroValidacaoEntrada(f"Formato nao suportado para '{nome_arquivo}': '{extensao}'.")

    formato_base = EXTENSOES_SUPORTADAS[extensao]
    if formato_base == "pdf":
        if not conteudo.lstrip().startswith(b"%PDF"):
            raise ErroValidacaoEntrada(f"Cabecalho PDF invalido em '{nome_arquivo}'.")
        formato_detectado = (
            FormatoEntrada.PDF_TEXTUAL.value
            if _pdf_e_textual(conteudo, cfg.extraction_ocr_min_chars_per_page)
            else FormatoEntrada.PDF_DIGITALIZADO.value
        )
    else:
        formato_detectado = formato_base

    mime_inferido, _ = mimetypes.guess_type(nome_arquivo)
    tipo_mime = tipo_mime_informado or mime_inferido or "application/octet-stream"

    return MetadadosEntradaValidada(
        nome_original=Path(nome_arquivo).name,
        extensao=extensao,
        tipo_mime=tipo_mime,
        formato_detectado=formato_detectado,
        tamanho_bytes=len(conteudo),
        sha256=calcular_sha256_bytes(conteudo),
    )
