# Validacao de formato, tamanho, integridade e classificacao de entrada multiformato (RF02)
import csv
from dataclasses import dataclass
from io import BytesIO, StringIO
import json
import mimetypes
from pathlib import Path
from collections.abc import Iterator
import re
from zipfile import BadZipFile, ZipFile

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


LIMITE_PAGINAS_PDF = 500
LIMITE_PAGINAS_OCR = 50
LIMITE_LINHAS_TABELA = 10_000
LIMITE_COLUNAS_TABELA = 256

_PARTES_OFFICE = {".docx": "word/document.xml", ".xlsx": "xl/workbook.xml"}
_TAG_HTML = re.compile(rb"<!doctype\s+html\b|<(?:html|head|body|main|article|div|p|table|section|h[1-6])\b", re.I)
_CONTROLE_BINARIO = re.compile(rb"[\x00-\x08\x0b\x0c\x0e-\x1f]")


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


def validar_pacote_office(conteudo: bytes, extensao: str) -> None:
    if not conteudo.startswith(b"PK\x03\x04"):
        raise ErroValidacaoEntrada("Cabeçalho do documento Office inválido.")
    try:
        with ZipFile(BytesIO(conteudo)) as pacote:
            partes = pacote.infolist()
            nomes = {parte.filename for parte in partes}
            if len(partes) > 2048 or len(nomes) != len(partes):
                raise ErroValidacaoEntrada("Quantidade ou nomes de partes Office inválidos.")
            if not {"[Content_Types].xml", "_rels/.rels", _PARTES_OFFICE[extensao]} <= nomes:
                raise ErroValidacaoEntrada("Estrutura interna incompatível com o formato Office.")
            if sum(parte.file_size for parte in partes) > 100 * 1024 * 1024:
                raise ErroValidacaoEntrada("Documento Office excede 100 MB descompactado.")
            for parte in partes:
                if parte.flag_bits & 1 or parte.file_size > max(1024 * 1024, parte.compress_size * 250):
                    raise ErroValidacaoEntrada("Documento Office criptografado ou com compressão excessiva.")
    except BadZipFile as exc:
        raise ErroValidacaoEntrada("Pacote Office corrompido.") from exc


def _audio_compativel(extensao: str, conteudo: bytes) -> bool:
    if extensao == ".wav":
        return len(conteudo) >= 16 and conteudo.startswith(b"RIFF") and conteudo[8:12] == b"WAVE"
    if extensao == ".ogg":
        return conteudo.startswith(b"OggS")
    if extensao == ".m4a":
        return len(conteudo) >= 12 and conteudo[4:8] == b"ftyp"
    if extensao == ".webm":
        cabecalho = conteudo[:512].lower()
        return conteudo.startswith(b"\x1a\x45\xdf\xa3") and (b"webm" in cabecalho or b"matroska" in cabecalho)
    return conteudo.startswith(b"ID3") or (
        len(conteudo) >= 4 and conteudo[0] == 0xFF and conteudo[1] & 0xE6 == 0xE2
    )


def decodificar_texto(conteudo: bytes) -> str:
    try:
        return conteudo.decode("utf-8-sig")
    except UnicodeDecodeError:
        return conteudo.decode("latin-1")


def ler_csv(conteudo: bytes) -> tuple[list[str], Iterator[tuple[int, list[str]]]]:
    texto = decodificar_texto(conteudo)
    try:
        dialeto = csv.Sniffer().sniff(texto[:4096], delimiters=",;\t|")
    except csv.Error:
        dialeto = csv.excel
    leitor = csv.reader(StringIO(texto, newline=""), dialeto, strict=True)
    try:
        primeira = next(leitor, [])
    except csv.Error as exc:
        raise ErroValidacaoEntrada("Cabeçalho CSV inválido.") from exc
    cabecalho = [c.strip() or f"coluna_{i}" for i, c in enumerate(primeira, start=1)]
    if len(cabecalho) > LIMITE_COLUNAS_TABELA or len(set(cabecalho)) != len(cabecalho):
        raise ErroValidacaoEntrada("CSV com número de colunas acima do limite ou nomes repetidos.")

    def registros():
        try:
            for num_linha, row in enumerate(leitor, start=2):
                if num_linha > LIMITE_LINHAS_TABELA + 1:
                    raise ErroValidacaoEntrada("CSV excede o limite de linhas.")
                if not any(celula.strip() for celula in row):
                    continue
                if len(row) != len(cabecalho):
                    raise ErroValidacaoEntrada(f"CSV na linha {num_linha} tem número inesperado de colunas.")
                yield num_linha, row
        except csv.Error as exc:
            raise ErroValidacaoEntrada("Estrutura CSV inválida.") from exc

    return cabecalho, registros()


def _validar_texto(formato: str, conteudo: bytes) -> None:
    if _CONTROLE_BINARIO.search(conteudo):
        raise ErroValidacaoEntrada("Arquivo de texto contém bytes binários.")
    if formato == "html" and not _TAG_HTML.search(conteudo[:16384]):
        raise ErroValidacaoEntrada("Estrutura HTML não identificada.")
    if formato == FormatoEntrada.CSV.value:
        cabecalho, registros = ler_csv(conteudo)
        if not cabecalho:
            raise ErroValidacaoEntrada("CSV sem cabeçalho.")
        for _ in registros:
            pass
    if formato == FormatoEntrada.JSON.value:
        try:
            json.loads(decodificar_texto(conteudo))
        except (ValueError, RecursionError) as exc:
            raise ErroValidacaoEntrada("JSON inválido ou com profundidade excessiva.") from exc


def _pdf_e_textual(conteudo: bytes, min_chars_por_pagina: int) -> bool:
    """Heuristica para diferenciar PDF textual de PDF digitalizado (imagem)."""
    try:
        import pymupdf

        with pymupdf.open(stream=conteudo, filetype="pdf") as doc:
            if doc.needs_pass or doc.page_count > LIMITE_PAGINAS_PDF:
                raise ErroValidacaoEntrada("PDF protegido ou com páginas acima do limite.")
            if doc.page_count == 0:
                raise ErroValidacaoEntrada("O PDF não contém páginas.")
            if doc.page_count <= 3:
                indices = list(range(doc.page_count))
            else:
                indices = sorted({0, 1, 2, doc.page_count // 2, doc.page_count - 1})
            total_chars = sum(len(doc[idx].get_text("text").strip()) for idx in indices)
            textual = (total_chars / len(indices)) >= min_chars_por_pagina
            if not textual and doc.page_count > LIMITE_PAGINAS_OCR:
                raise ErroValidacaoEntrada(f"PDF digitalizado excede o limite de {LIMITE_PAGINAS_OCR} páginas.")
            return textual
    except ImportError:
        # Sem PyMuPDF no ambiente minimo, verifica ocorrencia basica de operadores de texto PDF
        return b"/Font" in conteudo and (b"BT" in conteudo or b"Tj" in conteudo)
    except ErroValidacaoEntrada:
        raise
    except Exception as exc:
        raise ErroValidacaoEntrada("PDF corrompido ou ilegível.") from exc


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
        raise ErroValidacaoEntrada(f"Arquivo '{nome_arquivo}' está vazio (0 bytes).")

    max_bytes = cfg.extraction_max_file_mb * 1024 * 1024
    if len(conteudo) > max_bytes:
        raise ErroValidacaoEntrada(
            f"Arquivo '{nome_arquivo}' excede o limite de {cfg.extraction_max_file_mb} MB."
        )

    extensao = Path(nome_arquivo).suffix.lower()
    if extensao not in EXTENSOES_SUPORTADAS:
        raise ErroValidacaoEntrada(f"O formato “{extensao}” do arquivo “{nome_arquivo}” não é aceito.")

    formato_base = EXTENSOES_SUPORTADAS[extensao]
    if formato_base == "pdf":
        if not conteudo.lstrip().startswith(b"%PDF"):
            raise ErroValidacaoEntrada(f"Cabeçalho PDF inválido em '{nome_arquivo}'.")
        formato_detectado = (
            FormatoEntrada.PDF_TEXTUAL.value
            if _pdf_e_textual(conteudo, cfg.extraction_ocr_min_chars_per_page)
            else FormatoEntrada.PDF_DIGITALIZADO.value
        )
    else:
        if extensao in _PARTES_OFFICE:
            validar_pacote_office(conteudo, extensao)
        elif formato_base == FormatoEntrada.AUDIO.value:
            if not _audio_compativel(extensao, conteudo):
                raise ErroValidacaoEntrada("Cabeçalho incompatível com o formato do áudio.")
        else:
            _validar_texto(formato_base, conteudo)
        formato_detectado = formato_base

    mime_inferido, _ = mimetypes.guess_type(nome_arquivo)
    tipo_mime = mime_inferido or tipo_mime_informado or "application/octet-stream"

    return MetadadosEntradaValidada(
        nome_original=Path(nome_arquivo).name,
        extensao=extensao,
        tipo_mime=tipo_mime,
        formato_detectado=formato_detectado,
        tamanho_bytes=len(conteudo),
        sha256=calcular_sha256_bytes(conteudo),
    )
