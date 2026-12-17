# Extratores multiformato (RF02 / RF03) preservando hierarquia, tabelas e proveniencia de origem
from dataclasses import dataclass, field
from datetime import date, time, timedelta
from io import BytesIO
import json
import os
from pathlib import Path
import re
import tempfile
from typing import Any

from backend.esquemas.solicitacao import FormatoEntrada
from engenharia_dados.configuracao_dados import ConfiguracaoDados, carregar_configuracao_dados
from engenharia_dados.extracao.openai_adaptador import AdaptadorOpenAI
from engenharia_dados.extracao.pii import mascarar_pii
from engenharia_dados.extracao.validador_entrada import (
    LIMITE_COLUNAS_TABELA,
    LIMITE_LINHAS_TABELA,
    LIMITE_PAGINAS_OCR,
    LIMITE_PAGINAS_PDF,
    decodificar_texto,
    ler_csv,
    validar_pacote_office,
)
from engenharia_dados.storage.silo_cliente import calcular_sha256_bytes

_RE_SECAO_NORMATIVA = re.compile(
    r"^(?:CAP[IÍ]TULO\s+[IVXLC\d]+|SE[CÇ][AÃ]O\s+[IVXLC\d]+|ANEXO\s+[IVXLC\d]+|Art\.?\s*\d+[º°]?)\b",
    re.IGNORECASE,
)
_RE_PLACEHOLDER_JS = re.compile(r"\[DD/MM/AAAA\]")
_WHISPER_MODEL_CACHE: Any = None


def _decodificar_audio_compat(
    input_file: Any,
    sampling_rate: int = 16000,
    split_stereo: bool = False,
):
    """Decodifica audio (.webm/.mp3/.wav/.ogg/.m4a) via PyAV sem argumentos removidos no PyAV >= 17."""
    import gc
    import av
    import numpy as np
    from faster_whisper.audio import _group_frames, _ignore_invalid_frames, _resample_frames

    resampler = av.audio.resampler.AudioResampler(
        format="s16",
        layout="mono" if not split_stereo else "stereo",
        rate=sampling_rate,
    )
    raw_buffer = BytesIO()
    dtype = None

    abrir_kwargs: dict[str, Any] = {"mode": "r"}
    try:
        container = av.open(input_file, **abrir_kwargs)
    except Exception:
        if isinstance(input_file, str) and input_file.lower().endswith(".webm"):
            container = av.open(input_file, mode="r", format="webm")
        else:
            raise

    with container:
        frames = container.decode(audio=0)
        frames = _ignore_invalid_frames(frames)
        frames = _group_frames(frames, 500000)
        frames = _resample_frames(frames, resampler)
        for frame in frames:
            array = frame.to_ndarray()
            dtype = array.dtype
            raw_buffer.write(array)

    del resampler
    gc.collect()

    if dtype is None:
        vazio = np.zeros(0, dtype=np.float32)
        return (vazio, vazio) if split_stereo else vazio

    audio = np.frombuffer(raw_buffer.getbuffer(), dtype=dtype).astype(np.float32) / 32768.0
    if split_stereo:
        return audio[0::2], audio[1::2]
    return audio


def _compatibilizar_faster_whisper() -> None:
    """Corrige incompatibilidade do faster-whisper 1.2 (metadata_errors='ignore') com PyAV >= 17."""
    import faster_whisper.audio as fw_audio
    import faster_whisper.transcribe as fw_transcribe

    if getattr(fw_audio.decode_audio, "_seduc_compat", False):
        return
    _decodificar_audio_compat._seduc_compat = True  # type: ignore[attr-defined]
    fw_audio.decode_audio = _decodificar_audio_compat
    fw_transcribe.decode_audio = _decodificar_audio_compat


def _obter_whisper_local() -> Any:
    global _WHISPER_MODEL_CACHE
    _compatibilizar_faster_whisper()
    if _WHISPER_MODEL_CACHE is None:
        from faster_whisper import WhisperModel

        _WHISPER_MODEL_CACHE = WhisperModel("base", device="cpu", compute_type="int8")
    return _WHISPER_MODEL_CACHE


def _mascarar_pii_json(
    valor: Any,
    *,
    preservar_institucional: bool = False,
) -> tuple[Any, bool, list[str]]:
    if isinstance(valor, str):
        info = mascarar_pii(valor, preservar_institucional=preservar_institucional)
        return info.texto_mascarado, info.pii_detectado, list(info.tipos_detectados)
    if isinstance(valor, list):
        lista: list[Any] = []
        detectado = False
        tipos: list[str] = []
        for item in valor:
            novo, det, ts = _mascarar_pii_json(
                item, preservar_institucional=preservar_institucional
            )
            lista.append(novo)
            if det:
                detectado = True
                for t in ts:
                    if t not in tipos:
                        tipos.append(t)
        return lista, detectado, tipos
    if isinstance(valor, dict):
        dicionario: dict[Any, Any] = {}
        detectado = False
        tipos = []
        for k, v in valor.items():
            novo, det, ts = _mascarar_pii_json(
                v, preservar_institucional=preservar_institucional
            )
            dicionario[k] = novo
            if det:
                detectado = True
                for t in ts:
                    if t not in tipos:
                        tipos.append(t)
        return dicionario, detectado, tipos
    return valor, False, []


@dataclass(frozen=True)
class ElementoExtraido:
    ordem: int
    tipo_elemento: str
    conteudo_texto: str
    elemento_hash: str
    secao_hierarquia: str | None = None
    pagina: int | None = None
    linha_inicio: int | None = None
    linha_fim: int | None = None
    dados_tabela_json: dict[str, Any] | list[Any] | None = None
    metadados_origem: dict[str, Any] = field(default_factory=dict)


@dataclass
class ResultadoExtracao:
    formato: str
    metodo_extracao: str
    elementos: list[ElementoExtraido] = field(default_factory=list)
    texto_consolidado: str = ""
    tabelas: list[dict[str, Any]] = field(default_factory=list)
    pii_detectado: bool = False
    tipos_pii: list[str] = field(default_factory=list)
    avisos: list[str] = field(default_factory=list)
    modelo_utilizado: str | None = None
    versao_prompt: str | None = None
    duracao_modelo_ms: int | None = None


def _hash_elemento(texto: str, contexto: str) -> str:
    return calcular_sha256_bytes(f"{contexto}::{texto}".encode("utf-8"))


def _limpar_nul(texto: str) -> str:
    return texto.replace("\x00", "") if "\x00" in texto else texto


def _limpar_nul_json(valor: Any) -> Any:
    if isinstance(valor, str):
        return _limpar_nul(valor)
    if isinstance(valor, list):
        return [_limpar_nul_json(v) for v in valor]
    if isinstance(valor, dict):
        return {_limpar_nul(str(k)) if isinstance(k, str) else k: _limpar_nul_json(v) for k, v in valor.items()}
    return valor


def _finalizar_resultado(
    *,
    formato: str,
    metodo: str,
    elementos: list[ElementoExtraido],
    tabelas: list[dict[str, Any]] | None = None,
    avisos: list[str] | None = None,
    aplicar_mascara_pii: bool = False,
    preservar_institucional: bool = False,
    modelo: str | None = None,
    versao_prompt: str | None = None,
    duracao_ms: int | None = None,
) -> ResultadoExtracao:
    elementos_limpos = [
        ElementoExtraido(
            ordem=el.ordem,
            tipo_elemento=_limpar_nul(el.tipo_elemento),
            conteudo_texto=_limpar_nul(el.conteudo_texto),
            elemento_hash=el.elemento_hash,
            secao_hierarquia=_limpar_nul(el.secao_hierarquia) if el.secao_hierarquia else None,
            pagina=el.pagina,
            linha_inicio=el.linha_inicio,
            linha_fim=el.linha_fim,
            dados_tabela_json=_limpar_nul_json(el.dados_tabela_json) if el.dados_tabela_json is not None else None,
            metadados_origem=_limpar_nul_json(el.metadados_origem),
        )
        for el in elementos
    ]
    tabelas_limpas = list(_limpar_nul_json(tabelas) if tabelas else [])
    texto_bruto = "\n\n".join(el.conteudo_texto for el in elementos_limpos if el.conteudo_texto.strip())
    info_pii = mascarar_pii(texto_bruto, preservar_institucional=preservar_institucional)
    pii_detectado = info_pii.pii_detectado
    tipos_pii = list(info_pii.tipos_detectados)

    tabelas_mascaradas, det_tab, tipos_tab = _mascarar_pii_json(
        tabelas_limpas, preservar_institucional=preservar_institucional
    )
    if det_tab:
        pii_detectado = True
        for t in tipos_tab:
            if t not in tipos_pii:
                tipos_pii.append(t)

    elementos_finais: list[ElementoExtraido] = []
    if aplicar_mascara_pii:
        for el in elementos_limpos:
            info_el = mascarar_pii(
                el.conteudo_texto, preservar_institucional=preservar_institucional
            )
            texto_seguro = info_el.texto_mascarado
            dados_tab_seguros = el.dados_tabela_json
            det_el_tab = False
            if dados_tab_seguros is not None:
                dados_tab_seguros, det_el_tab, tipos_el_tab = _mascarar_pii_json(
                    dados_tab_seguros, preservar_institucional=preservar_institucional
                )
                if det_el_tab:
                    pii_detectado = True
                    for t in tipos_el_tab:
                        if t not in tipos_pii:
                            tipos_pii.append(t)
            elementos_finais.append(
                ElementoExtraido(
                    ordem=el.ordem,
                    tipo_elemento=el.tipo_elemento,
                    conteudo_texto=texto_seguro,
                    elemento_hash=_hash_elemento(
                        texto_seguro,
                        f"{el.ordem}:{el.pagina}:{el.linha_inicio}",
                    )
                    if (info_el.pii_detectado or det_el_tab)
                    else el.elemento_hash,
                    secao_hierarquia=el.secao_hierarquia,
                    pagina=el.pagina,
                    linha_inicio=el.linha_inicio,
                    linha_fim=el.linha_fim,
                    dados_tabela_json=dados_tab_seguros,
                    metadados_origem=el.metadados_origem,
                )
            )
        texto_final = info_pii.texto_mascarado
        tabelas_finais = tabelas_mascaradas
    else:
        for el in elementos_limpos:
            if el.dados_tabela_json is not None:
                _, det_el_tab, tipos_el_tab = _mascarar_pii_json(
                    el.dados_tabela_json, preservar_institucional=preservar_institucional
                )
                if det_el_tab:
                    pii_detectado = True
                    for t in tipos_el_tab:
                        if t not in tipos_pii:
                            tipos_pii.append(t)
        elementos_finais = elementos_limpos
        texto_final = texto_bruto
        tabelas_finais = tabelas_limpas

    return ResultadoExtracao(
        formato=formato,
        metodo_extracao=metodo,
        elementos=elementos_finais,
        texto_consolidado=texto_final,
        tabelas=tabelas_finais,
        pii_detectado=pii_detectado,
        tipos_pii=tipos_pii,
        avisos=list(avisos or []),
        modelo_utilizado=modelo,
        versao_prompt=versao_prompt,
        duracao_modelo_ms=duracao_ms,
    )


def _extrair_texto_puro(conteudo: bytes, nome_arquivo: str) -> list[ElementoExtraido]:
    texto = decodificar_texto(conteudo)
    elementos: list[ElementoExtraido] = []
    secao_atual: str | None = None
    for idx, linha in enumerate(texto.splitlines(), start=1):
        limpa = linha.strip()
        if not limpa:
            continue
        if _RE_SECAO_NORMATIVA.match(limpa):
            secao_atual = limpa[:200]
        elementos.append(
            ElementoExtraido(
                ordem=len(elementos) + 1,
                tipo_elemento="linha_texto",
                secao_hierarquia=secao_atual,
                linha_inicio=idx,
                linha_fim=idx,
                conteudo_texto=limpa,
                elemento_hash=_hash_elemento(limpa, f"{nome_arquivo}:{idx}"),
                metadados_origem={"arquivo": nome_arquivo, "linha": idx},
            )
        )
    return elementos


def _extrair_csv(conteudo: bytes, nome_arquivo: str) -> tuple[list[ElementoExtraido], list[dict[str, Any]], list[str]]:
    cabecalho, linhas = ler_csv(conteudo)
    if not cabecalho:
        return [], [], ["CSV sem linhas."]

    avisos: list[str] = []
    registros: list[dict[str, Any]] = []
    elementos: list[ElementoExtraido] = []

    for num_linha, row in linhas:
        registro: dict[str, Any] = {}
        for col_idx, nome_col in enumerate(cabecalho):
            valor = row[col_idx].strip() if col_idx < len(row) else ""
            registro[nome_col] = valor if valor != "" else None
        registros.append({"linha": num_linha, "dados": registro})
        resumo = " | ".join(f"{k}={v}" for k, v in registro.items() if v is not None)
        elementos.append(
            ElementoExtraido(
                ordem=len(elementos) + 1,
                tipo_elemento="registro_tabular",
                linha_inicio=num_linha,
                linha_fim=num_linha,
                conteudo_texto=resumo or f"Linha {num_linha} sem valores preenchidos",
                dados_tabela_json=registro,
                elemento_hash=_hash_elemento(json.dumps(registro, sort_keys=True), f"{nome_arquivo}:{num_linha}"),
                metadados_origem={"arquivo": nome_arquivo, "linha": num_linha},
            )
        )
    if len(registros) == 0:
        avisos.append("O CSV contém apenas o cabeçalho, sem linhas de dados.")
    return elementos, [{"aba": "csv", "colunas": cabecalho, "registros": registros}], avisos


def _extrair_xlsx(conteudo: bytes, nome_arquivo: str) -> tuple[list[ElementoExtraido], list[dict[str, Any]], list[str]]:
    import openpyxl

    validar_pacote_office(conteudo, ".xlsx")
    wb = openpyxl.load_workbook(BytesIO(conteudo), read_only=True, data_only=True)
    elementos: list[ElementoExtraido] = []
    tabelas: list[dict[str, Any]] = []
    avisos: list[str] = []

    try:
        if len(wb.sheetnames) > 25:
            raise ValueError("Planilha excede o limite de abas.")
        total_linhas = 0
        for nome_aba in wb.sheetnames:
            ws = wb[nome_aba]
            if ws.max_column is not None and ws.max_column > LIMITE_COLUNAS_TABELA:
                raise ValueError("Planilha excede o limite de colunas.")
            ws.reset_dimensions()
            linhas_iter = ws.iter_rows(values_only=True)
            primeira = next(linhas_iter, None)
            if primeira is None:
                avisos.append(f"A aba “{nome_aba}” está vazia.")
                continue
            if len(primeira) > LIMITE_COLUNAS_TABELA:
                raise ValueError("Planilha excede o limite de colunas.")
            cabecalho = [
                str(c).strip() if c is not None and str(c).strip() else f"coluna_{i}"
                for i, c in enumerate(primeira, start=1)
            ]
            if len(set(cabecalho)) != len(cabecalho):
                raise ValueError(f"Aba '{nome_aba}' com nomes de colunas repetidos.")
            registros_aba: list[dict[str, Any]] = []
            for num_linha, row in enumerate(linhas_iter, start=2):
                total_linhas += 1
                if total_linhas > LIMITE_LINHAS_TABELA or len(row or ()) > LIMITE_COLUNAS_TABELA:
                    raise ValueError("Planilha excede o limite de linhas ou colunas.")
                if row is None or all(v is None or str(v).strip() == "" for v in row):
                    continue
                registro: dict[str, Any] = {}
                for col_idx, nome_col in enumerate(cabecalho):
                    val = row[col_idx] if col_idx < len(row) else None
                    if isinstance(val, str):
                        val = val.strip() or None
                    elif isinstance(val, (date, time)):
                        val = val.isoformat()
                    elif isinstance(val, timedelta):
                        val = str(val)
                    registro[nome_col] = val
                registros_aba.append({"linha": num_linha, "dados": registro})
                resumo = " | ".join(f"{k}={v}" for k, v in registro.items() if v is not None)
                elementos.append(
                    ElementoExtraido(
                        ordem=len(elementos) + 1,
                        tipo_elemento="registro_tabular",
                        secao_hierarquia=nome_aba,
                        linha_inicio=num_linha,
                        linha_fim=num_linha,
                        conteudo_texto=resumo,
                        dados_tabela_json=registro,
                        elemento_hash=_hash_elemento(
                            json.dumps(registro, sort_keys=True, default=str),
                            f"{nome_arquivo}:{nome_aba}:{num_linha}",
                        ),
                        metadados_origem={"arquivo": nome_arquivo, "aba": nome_aba, "linha": num_linha},
                    )
                )
            tabelas.append({"aba": nome_aba, "colunas": cabecalho, "registros": registros_aba})
    finally:
        wb.close()

    return elementos, tabelas, avisos


def _limpar_html_simples(valor: str | None) -> str:
    if not valor:
        return ""
    if "<" not in valor:
        return " ".join(valor.split())
    try:
        from bs4 import BeautifulSoup

        sopa = BeautifulSoup(valor, "html.parser")
        for tag in sopa(["script", "style", "noscript", "svg"]):
            tag.decompose()
        return " ".join(sopa.get_text(" ", strip=True).split())
    except Exception:
        return " ".join(re.sub(r"<[^>]+>", " ", valor).split())


def _extrair_json_portal_mt(
    dados: dict[str, Any],
    nome_arquivo: str,
) -> tuple[list[ElementoExtraido], list[dict[str, Any]]]:
    """Desmembra JSON do catalogo Portal MT (/v1/catalog/<slug>/load) em blocos limpos por secao e municipio."""
    elementos: list[ElementoExtraido] = []
    tabelas: list[dict[str, Any]] = []
    slug = str(dados.get("slug") or "")
    nome = str(dados.get("name") or slug)
    orgao = (dados.get("department") or {}).get("name") or "SEDUC-MT"
    descricao = _limpar_html_simples(str(dados.get("description") or ""))
    resumo_linhas = [
        f"Serviço ou projeto: {nome}",
        f"Órgão: {orgao}",
        f"Gratuito: {'Sim' if dados.get('isFree') else 'Não'} | "
        f"Online: {'Sim' if dados.get('isOnline') else 'Não'} | "
        f"Digital: {'Sim' if dados.get('isDigital') else 'Não'}",
        f"Público: {', '.join(str(t) for t in (dados.get('targets') or [])) or 'Cidadão'}",
        f"Link oficial: {str(dados.get('link') or '').strip()}",
        f"Descrição: {descricao}",
    ]
    resumo_texto = "\n".join(resumo_linhas)
    elementos.append(
        ElementoExtraido(
            ordem=1,
            tipo_elemento="portal_mt_resumo",
            secao_hierarquia="Resumo do serviço ou projeto",
            conteudo_texto=resumo_texto,
            dados_tabela_json={
                "slug": slug,
                "nome": nome,
                "orgao": orgao,
                "gratuito": bool(dados.get("isFree")),
                "online": bool(dados.get("isOnline")),
                "link": str(dados.get("link") or "").strip(),
            },
            elemento_hash=_hash_elemento(resumo_texto, f"{nome_arquivo}:portal_mt:resumo"),
            metadados_origem={"arquivo": nome_arquivo, "slug": slug, "bloco": "resumo"},
        )
    )

    for idx_info, info in enumerate(dados.get("info") or [], start=1):
        titulo = str(info.get("title") or f"Informação {idx_info}").strip()
        texto = _limpar_html_simples(str(info.get("text") or ""))
        if not texto:
            continue
        conteudo_el = f"{titulo}: {texto}"
        elementos.append(
            ElementoExtraido(
                ordem=len(elementos) + 1,
                tipo_elemento="portal_mt_info",
                secao_hierarquia=f"Informações / {titulo}"[:250],
                conteudo_texto=conteudo_el,
                elemento_hash=_hash_elemento(conteudo_el, f"{nome_arquivo}:info:{idx_info}"),
                metadados_origem={
                    "arquivo": nome_arquivo,
                    "slug": slug,
                    "bloco": "info",
                    "titulo": titulo,
                    "id_estrutural": f"info:{idx_info}",
                },
            )
        )

    for idx_step, step in enumerate(dados.get("steps") or [], start=1):
        step_nome = str(step.get("name") or f"Etapa {idx_step}").strip()
        canal = str(step.get("channel") or "").strip()
        texto = _limpar_html_simples(str(step.get("htmlContent") or step.get("description") or ""))
        if not texto:
            continue
        conteudo_el = f"{step_nome} ({canal or 'geral'}): {texto}"
        elementos.append(
            ElementoExtraido(
                ordem=len(elementos) + 1,
                tipo_elemento="portal_mt_etapa",
                secao_hierarquia=f"Como acessar / {step_nome}"[:250],
                conteudo_texto=conteudo_el,
                elemento_hash=_hash_elemento(conteudo_el, f"{nome_arquivo}:step:{idx_step}"),
                metadados_origem={
                    "arquivo": nome_arquivo,
                    "slug": slug,
                    "bloco": "steps",
                    "canal": canal,
                    "id_estrutural": f"step:{idx_step}",
                },
            )
        )

    secoes_por_cidade: dict[str, list[dict[str, Any]]] = {}
    for sec in dados.get("departmentSections") or []:
        if sec.get("active") is False:
            continue
        cidade = str(sec.get("city") or "Mato Grosso").strip()
        secoes_por_cidade.setdefault(cidade, []).append(
            {
                "nome": str(sec.get("name") or "").strip(),
                "endereco": str(sec.get("address") or "").strip(),
                "bairro": str(sec.get("district") or "").strip(),
                "municipio": cidade,
                "horario": str(sec.get("openingTime") or "").strip() or None,
                "telefone": sec.get("telephone") or sec.get("whatsapp"),
                "email": sec.get("email"),
            }
        )

    unidades_todas: list[dict[str, Any]] = []
    for cidade in sorted(secoes_por_cidade):
        lista = secoes_por_cidade[cidade]
        unidades_todas.extend(lista)
        for offset in range(0, len(lista), 15):
            lote = lista[offset : offset + 15]
            linhas_lote = [
                f"- {u['nome']} | {u['endereco']} ({u['bairro']}) - {u['municipio']}"
                + (f" | Horário: {u['horario']}" if u["horario"] else "")
                for u in lote
            ]
            texto_lote = f"Unidades de atendimento em {cidade} ({len(lote)}):\n" + "\n".join(linhas_lote)
            elementos.append(
                ElementoExtraido(
                    ordem=len(elementos) + 1,
                    tipo_elemento="portal_mt_unidades",
                    secao_hierarquia=f"Unidades de atendimento / {cidade}"[:250],
                    conteudo_texto=texto_lote,
                    dados_tabela_json=lote,
                    elemento_hash=_hash_elemento(
                        texto_lote,
                        f"{nome_arquivo}:unidades:{cidade}:{offset}",
                    ),
                    metadados_origem={
                        "arquivo": nome_arquivo,
                        "slug": slug,
                        "bloco": "departmentSections",
                        "municipio": cidade,
                        "id_estrutural": f"unidades:{cidade}:{offset}",
                    },
                )
            )

    if unidades_todas:
        tabelas.append({"aba": "unidades_portal_mt", "registros": unidades_todas})

    return elementos, tabelas


def _objeto_json_sem_duplicatas(pares: list[tuple[str, Any]]) -> dict[str, Any]:
    objeto = dict(pares)
    if len(objeto) != len(pares):
        raise ValueError("Objeto JSON com chaves repetidas.")
    return objeto


def _extrair_json(conteudo: bytes, nome_arquivo: str) -> tuple[list[ElementoExtraido], list[dict[str, Any]]]:
    dados = json.loads(decodificar_texto(conteudo), object_pairs_hook=_objeto_json_sem_duplicatas)
    if (
        isinstance(dados, dict)
        and "slug" in dados
        and "name" in dados
        and any(k in dados for k in ("info", "steps", "departmentSections"))
    ):
        return _extrair_json_portal_mt(dados, nome_arquivo)

    itens = dados if isinstance(dados, list) else [dados]
    elementos: list[ElementoExtraido] = []
    for idx, item in enumerate(itens, start=1):
        serializado = json.dumps(item, ensure_ascii=False, sort_keys=True, allow_nan=False)
        elementos.append(
            ElementoExtraido(
                ordem=idx,
                tipo_elemento="objeto_json",
                linha_inicio=idx,
                linha_fim=idx,
                conteudo_texto=serializado,
                dados_tabela_json=item if isinstance(item, (dict, list)) else {"valor": item},
                elemento_hash=_hash_elemento(serializado, f"{nome_arquivo}:json:{idx}"),
                metadados_origem={"arquivo": nome_arquivo, "indice_json": idx},
            )
        )
    return elementos, [{"aba": "json", "registros": itens}]


def _extrair_docx(conteudo: bytes, nome_arquivo: str) -> tuple[list[ElementoExtraido], list[dict[str, Any]]]:
    import docx

    validar_pacote_office(conteudo, ".docx")
    doc = docx.Document(BytesIO(conteudo))
    elementos: list[ElementoExtraido] = []
    tabelas: list[dict[str, Any]] = []
    secao_atual: str | None = None

    for idx, paragrafo in enumerate(doc.paragraphs, start=1):
        texto = paragrafo.text.strip()
        if not texto:
            continue
        estilo = getattr(paragrafo.style, "name", "") or ""
        if estilo.startswith("Heading") or _RE_SECAO_NORMATIVA.match(texto):
            secao_atual = texto[:250]
        elementos.append(
            ElementoExtraido(
                ordem=len(elementos) + 1,
                tipo_elemento="paragrafo",
                secao_hierarquia=secao_atual,
                linha_inicio=idx,
                linha_fim=idx,
                conteudo_texto=texto,
                elemento_hash=_hash_elemento(texto, f"{nome_arquivo}:p:{idx}"),
                metadados_origem={"arquivo": nome_arquivo, "paragrafo": idx, "estilo": estilo},
            )
        )

    for t_idx, tabela in enumerate(doc.tables, start=1):
        linhas_tab = [[cel.text.strip() for cel in row.cells] for row in tabela.rows]
        if not linhas_tab:
            continue
        tabelas.append({"tabela_idx": t_idx, "linhas": linhas_tab})
        texto_tab = "\n".join(" | ".join(l) for l in linhas_tab)
        elementos.append(
            ElementoExtraido(
                ordem=len(elementos) + 1,
                tipo_elemento="tabela",
                secao_hierarquia=secao_atual,
                conteudo_texto=texto_tab,
                dados_tabela_json=linhas_tab,
                elemento_hash=_hash_elemento(texto_tab, f"{nome_arquivo}:tab:{t_idx}"),
                metadados_origem={"arquivo": nome_arquivo, "tabela_idx": t_idx},
            )
        )

    return elementos, tabelas


def localizar_tabelas_pdf(pagina: Any) -> Any:
    # O analisador de layout do PyMuPDF 2.2 pode encerrar o processo em PDFs
    # com tabelas. A detecção geométrica também funciona nas versões anteriores.
    try:
        return pagina.find_tables(use_layout=False)
    except TypeError as exc:
        if "use_layout" not in str(exc):
            raise
        return pagina.find_tables()


def _extrair_pdf_textual(conteudo: bytes, nome_arquivo: str) -> tuple[list[ElementoExtraido], list[dict[str, Any]]]:
    import pymupdf

    elementos: list[ElementoExtraido] = []
    tabelas: list[dict[str, Any]] = []
    secao_atual: str | None = None

    with pymupdf.open(stream=conteudo, filetype="pdf") as doc:
        if doc.needs_pass or doc.page_count > LIMITE_PAGINAS_PDF:
            raise ValueError("PDF protegido ou com páginas acima do limite.")
        extrair_tabelas = doc.page_count <= 80
        for num_pag in range(doc.page_count):
            pagina = doc[num_pag]
            pag_1based = num_pag + 1
            texto_pag = pagina.get_text("text")
            blocos = [b.strip() for b in re.split(r"\n\s*\n", texto_pag) if b.strip()]
            for idx_bloco, bloco in enumerate(blocos, start=1):
                primeira_linha = bloco.splitlines()[0].strip()
                if _RE_SECAO_NORMATIVA.match(primeira_linha):
                    secao_atual = primeira_linha[:250]
                elementos.append(
                    ElementoExtraido(
                        ordem=len(elementos) + 1,
                        tipo_elemento="artigo" if _RE_SECAO_NORMATIVA.match(primeira_linha) else "bloco_pdf",
                        secao_hierarquia=secao_atual,
                        pagina=pag_1based,
                        conteudo_texto=bloco,
                        elemento_hash=_hash_elemento(bloco, f"{nome_arquivo}:pag:{pag_1based}:{idx_bloco}"),
                        metadados_origem={
                            "arquivo": nome_arquivo,
                            "pagina": pag_1based,
                            "id_estrutural": f"pag:{pag_1based}:bloco:{idx_bloco}",
                        },
                    )
                )

            if extrair_tabelas and hasattr(pagina, "find_tables"):
                finder = localizar_tabelas_pdf(pagina)
                for t_idx, tab in enumerate(finder.tables, start=1):
                    dados_tab = tab.extract()
                    if dados_tab:
                        tabelas.append({"pagina": pag_1based, "tabela_idx": t_idx, "linhas": dados_tab})

    return elementos, tabelas


def _extrair_pdf_digitalizado(
    conteudo: bytes,
    nome_arquivo: str,
    config: ConfiguracaoDados,
    *,
    aplicar_mascara_pii: bool = False,
    preservar_institucional: bool = False,
) -> ResultadoExtracao:
    import pymupdf
    from PIL import Image

    elementos: list[ElementoExtraido] = []
    avisos: list[str] = []
    adaptador_openai = AdaptadorOpenAI(config)
    modelo_usado: str | None = None
    versao_prompt: str | None = None
    duracao_total_ms = 0
    usar_vision = config.extraction_ocr_provider.strip().lower() == "openai"
    metodo = "openai_vision" if usar_vision else "ocr_tesseract"

    with pymupdf.open(stream=conteudo, filetype="pdf") as doc:
        if doc.needs_pass or doc.page_count > LIMITE_PAGINAS_OCR:
            raise ValueError("PDF protegido ou com páginas acima do limite de OCR.")
        for num_pag in range(doc.page_count):
            pag_1based = num_pag + 1
            pagina = doc[num_pag]
            largura = pagina.rect.width * 150 / 72
            altura = pagina.rect.height * 150 / 72
            if max(largura, altura) > 8000 or largura * altura > 16_000_000:
                raise ValueError("Página do PDF excede as dimensões de OCR.")
            pix = pagina.get_pixmap(dpi=150)
            img_bytes = pix.tobytes("png")
            texto_ocr = ""

            if not usar_vision:
                try:
                    import pytesseract

                    imagem = Image.open(BytesIO(img_bytes))
                    texto_ocr = pytesseract.image_to_string(imagem, lang="por", timeout=15).strip()
                except Exception as exc:
                    avisos.append(
                        f"Página {pag_1based}: OCR local indisponível ({type(exc).__name__})."
                    )
            else:
                if adaptador_openai.disponivel:
                    resp = adaptador_openai.ocr_imagem_pagina(img_bytes, pag_1based)
                    if resp.conteudo:
                        texto_ocr = resp.conteudo
                        modelo_usado = resp.modelo
                        versao_prompt = resp.versao_prompt
                        duracao_total_ms += resp.duracao_ms
                else:
                    avisos.append(
                        f"Página {pag_1based}: OCR pela OpenAI indisponível. A chave da API está ausente."
                    )

            if not texto_ocr:
                avisos.append(f"Página {pag_1based} sem texto legível após o reconhecimento óptico de caracteres.")
                continue

            elementos.append(
                ElementoExtraido(
                    ordem=len(elementos) + 1,
                    tipo_elemento="pagina_ocr",
                    pagina=pag_1based,
                    conteudo_texto=texto_ocr,
                    elemento_hash=_hash_elemento(texto_ocr, f"{nome_arquivo}:ocr:{pag_1based}"),
                    metadados_origem={
                        "arquivo": nome_arquivo,
                        "pagina": pag_1based,
                        "ocr": metodo,
                        "id_estrutural": f"ocr:pag:{pag_1based}",
                    },
                )
            )

    return _finalizar_resultado(
        formato=FormatoEntrada.PDF_DIGITALIZADO.value,
        metodo=metodo,
        elementos=elementos,
        avisos=avisos,
        aplicar_mascara_pii=aplicar_mascara_pii,
        preservar_institucional=preservar_institucional,
        modelo=modelo_usado,
        versao_prompt=versao_prompt,
        duracao_ms=duracao_total_ms or None,
    )


def _extrair_audio(
    conteudo: bytes,
    nome_arquivo: str,
    config: ConfiguracaoDados,
    *,
    aplicar_mascara_pii: bool = False,
    preservar_institucional: bool = False,
) -> ResultadoExtracao:
    adaptador_openai = AdaptadorOpenAI(config)
    usar_openai = config.extraction_audio_provider.strip().lower() == "openai"

    if usar_openai:
        resp = adaptador_openai.transcrever_audio(conteudo, nome_arquivo)
        texto = resp.conteudo
        elemento = ElementoExtraido(
            ordem=1,
            tipo_elemento="transcricao_audio",
            conteudo_texto=texto,
            elemento_hash=_hash_elemento(texto, f"{nome_arquivo}:audio"),
            metadados_origem={"arquivo": nome_arquivo, "modelo": resp.modelo},
        )
        return _finalizar_resultado(
            formato=FormatoEntrada.AUDIO.value,
            metodo="openai_whisper",
            elementos=[elemento] if texto else [],
            aplicar_mascara_pii=aplicar_mascara_pii,
            preservar_institucional=preservar_institucional,
            modelo=resp.modelo,
            versao_prompt=resp.versao_prompt,
            duracao_ms=resp.duracao_ms,
        )

    sufixo = Path(nome_arquivo).suffix or ".wav"
    tmp_path: str | None = None
    try:
        with tempfile.NamedTemporaryFile(suffix=sufixo, delete=False) as tmp:
            tmp.write(conteudo)
            tmp.flush()
            tmp_path = tmp.name
        modelo = _obter_whisper_local()
        segmentos, _ = modelo.transcribe(tmp_path, language="pt")
        texto = " ".join(seg.text.strip() for seg in segmentos).strip()
    finally:
        if tmp_path and os.path.exists(tmp_path):
            try:
                os.unlink(tmp_path)
            except OSError:
                pass

    elemento = ElementoExtraido(
        ordem=1,
        tipo_elemento="transcricao_audio",
        conteudo_texto=texto,
        elemento_hash=_hash_elemento(texto, f"{nome_arquivo}:audio_local"),
        metadados_origem={"arquivo": nome_arquivo, "modelo": "faster-whisper-base"},
    )
    return _finalizar_resultado(
        formato=FormatoEntrada.AUDIO.value,
        metodo="faster_whisper_local",
        elementos=[elemento] if texto else [],
        aplicar_mascara_pii=aplicar_mascara_pii,
        preservar_institucional=preservar_institucional,
        modelo="faster-whisper-base",
    )


def _extrair_html(conteudo: bytes, nome_arquivo: str) -> tuple[list[ElementoExtraido], list[dict[str, Any]], list[str]]:
    from bs4 import BeautifulSoup

    html_texto = decodificar_texto(conteudo)
    soup = BeautifulSoup(html_texto, "html.parser")
    for tag in soup(["script", "style", "noscript", "svg"]):
        tag.decompose()

    avisos: list[str] = []
    if _RE_PLACEHOLDER_JS.search(soup.get_text(" ")):
        avisos.append("O HTML contém campos de data [DD/MM/AAAA] preenchidos pelo JavaScript.")

    alvo = soup
    conteiner_principal = (
        soup.find("main")
        or soup.find("section", id="content")
        or soup.find(id="main-content")
    )
    if conteiner_principal is not None:
        texto_principal = " ".join(conteiner_principal.get_text(" ", strip=True).split())
        if len(texto_principal) >= 80:
            for tag_ruido in conteiner_principal(["footer"]):
                tag_ruido.decompose()
            alvo = conteiner_principal

    elementos: list[ElementoExtraido] = []
    tabelas: list[dict[str, Any]] = []
    secao_atual: str | None = None
    textos_vistos: set[str] = set()

    for idx_tag, tag in enumerate(alvo.find_all(["h1", "h2", "h3", "h4", "p", "li", "article"]), start=1):
        if tag.name == "article" and tag.find(["h1", "h2", "h3", "h4", "p", "li"]):
            continue
        texto = " ".join(tag.get_text(" ", strip=True).split())
        if not texto or len(texto) < 3 or texto in textos_vistos:
            continue
        textos_vistos.add(texto)
        if tag.name in ("h1", "h2", "h3", "h4"):
            secao_atual = texto[:250]
        elementos.append(
            ElementoExtraido(
                ordem=len(elementos) + 1,
                tipo_elemento="html_secao" if tag.name.startswith("h") else "html_bloco",
                secao_hierarquia=secao_atual,
                conteudo_texto=texto,
                elemento_hash=_hash_elemento(texto, f"{nome_arquivo}:html:{idx_tag}"),
                metadados_origem={
                    "arquivo": nome_arquivo,
                    "tag": tag.name,
                    "id_estrutural": f"html:{tag.name}:{idx_tag}",
                },
            )
        )

    for idx_jca, bloco_jca in enumerate(alvo.select(".journal-content-article"), start=1):
        texto_jca = " ".join(bloco_jca.get_text(" ", strip=True).split())
        if not texto_jca or len(texto_jca) < 30:
            continue
        # Evita duplicar se o conteudo integral ja foi coberto por <p>/<li>/<h*>
        coberto = sum(len(t) for t in textos_vistos if t in texto_jca)
        if coberto >= int(len(texto_jca) * 0.7):
            continue
        if texto_jca not in textos_vistos:
            textos_vistos.add(texto_jca)
            elementos.append(
                ElementoExtraido(
                    ordem=len(elementos) + 1,
                    tipo_elemento="html_bloco",
                    secao_hierarquia=secao_atual,
                    conteudo_texto=texto_jca,
                    elemento_hash=_hash_elemento(texto_jca, f"{nome_arquivo}:jca:{idx_jca}"),
                    metadados_origem={
                        "arquivo": nome_arquivo,
                        "tag": "journal-content-article",
                        "id_estrutural": f"html:jca:{idx_jca}",
                    },
                )
            )

    for t_idx, tab in enumerate(alvo.find_all("table"), start=1):
        linhas_tab = [
            [c.get_text(" ", strip=True) for c in tr.find_all(["th", "td"])]
            for tr in tab.find_all("tr")
        ]
        linhas_tab = [l for l in linhas_tab if any(l)]
        if linhas_tab:
            tabelas.append({"tabela_idx": t_idx, "linhas": linhas_tab})

    return elementos, tabelas, avisos


def extrair_conteudo_multiformato(
    nome_arquivo: str,
    conteudo: bytes,
    formato: str,
    *,
    mascarar_pii_nos_elementos: bool = False,
    preservar_institucional: bool = False,
    config: ConfiguracaoDados | None = None,
    midia_sensivel: bool = False,
) -> ResultadoExtracao:
    """Roteia o arquivo para o extrator adequado ao formato preservando proveniencia (RF02/RF03)."""
    cfg = config or carregar_configuracao_dados()
    if len(conteudo) > cfg.extraction_max_file_mb * 1024 * 1024:
        raise ValueError("Arquivo excede o limite de extração.")
    if midia_sensivel:
        cfg = cfg.model_copy(update={"extraction_audio_provider": "local", "extraction_ocr_provider": "tesseract"})

    if formato == FormatoEntrada.TEXTO.value:
        elementos = _extrair_texto_puro(conteudo, nome_arquivo)
        return _finalizar_resultado(
            formato=formato,
            metodo="texto_direto",
            elementos=elementos,
            aplicar_mascara_pii=mascarar_pii_nos_elementos,
            preservar_institucional=preservar_institucional,
        )

    if formato == FormatoEntrada.CSV.value:
        elementos, tabelas, avisos = _extrair_csv(conteudo, nome_arquivo)
        return _finalizar_resultado(
            formato=formato,
            metodo="csv_parser",
            elementos=elementos,
            tabelas=tabelas,
            avisos=avisos,
            aplicar_mascara_pii=mascarar_pii_nos_elementos,
            preservar_institucional=preservar_institucional,
        )

    if formato == FormatoEntrada.XLSX.value:
        elementos, tabelas, avisos = _extrair_xlsx(conteudo, nome_arquivo)
        return _finalizar_resultado(
            formato=formato,
            metodo="openpyxl_parser",
            elementos=elementos,
            tabelas=tabelas,
            avisos=avisos,
            aplicar_mascara_pii=mascarar_pii_nos_elementos,
            preservar_institucional=preservar_institucional,
        )

    if formato == FormatoEntrada.JSON.value:
        elementos, tabelas = _extrair_json(conteudo, nome_arquivo)
        return _finalizar_resultado(
            formato=formato,
            metodo="json_parser",
            elementos=elementos,
            tabelas=tabelas,
            aplicar_mascara_pii=mascarar_pii_nos_elementos,
            preservar_institucional=preservar_institucional,
        )

    if formato == FormatoEntrada.DOCX.value:
        elementos, tabelas = _extrair_docx(conteudo, nome_arquivo)
        return _finalizar_resultado(
            formato=formato,
            metodo="python_docx",
            elementos=elementos,
            tabelas=tabelas,
            aplicar_mascara_pii=mascarar_pii_nos_elementos,
            preservar_institucional=preservar_institucional,
        )

    if formato == FormatoEntrada.PDF_TEXTUAL.value:
        elementos, tabelas = _extrair_pdf_textual(conteudo, nome_arquivo)
        return _finalizar_resultado(
            formato=formato,
            metodo="pymupdf_textual",
            elementos=elementos,
            tabelas=tabelas,
            aplicar_mascara_pii=mascarar_pii_nos_elementos,
            preservar_institucional=preservar_institucional,
        )

    if formato == FormatoEntrada.PDF_DIGITALIZADO.value:
        return _extrair_pdf_digitalizado(
            conteudo,
            nome_arquivo,
            cfg,
            aplicar_mascara_pii=mascarar_pii_nos_elementos,
            preservar_institucional=preservar_institucional,
        )

    if formato == FormatoEntrada.AUDIO.value:
        return _extrair_audio(
            conteudo,
            nome_arquivo,
            cfg,
            aplicar_mascara_pii=mascarar_pii_nos_elementos,
            preservar_institucional=preservar_institucional,
        )

    if formato == "html":
        elementos, tabelas, avisos = _extrair_html(conteudo, nome_arquivo)
        return _finalizar_resultado(
            formato=formato,
            metodo="beautifulsoup_html",
            elementos=elementos,
            tabelas=tabelas,
            avisos=avisos,
            aplicar_mascara_pii=mascarar_pii_nos_elementos,
            preservar_institucional=preservar_institucional,
        )

    raise ValueError(f"Formato sem extrator registrado: '{formato}'.")
