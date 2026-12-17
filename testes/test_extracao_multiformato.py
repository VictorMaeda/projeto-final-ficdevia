"""Testes multiformato (RF02/RF03), mascaramento LGPD em tabelas e ancora estrutural RF05."""

from __future__ import annotations

from datetime import datetime
from io import BytesIO
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import docx
import openpyxl
import pymupdf
import pytest

from engenharia_dados.banco.adaptador_elementos import construir_elementos_chunking
from engenharia_dados.banco.conexao_dados import (
    criar_engine_dados,
    criar_fabrica_sessao_dados,
    criar_tabelas_dados,
)
from engenharia_dados.banco.repositorios_dados import (
    RepositorioAcervoEstruturado,
    RepositorioCatalogo,
)
from engenharia_dados.configuracao_dados import ConfiguracaoDados
from engenharia_dados.extracao.extratores import extrair_conteudo_multiformato
from engenharia_dados.extracao.openai_adaptador import RespostaOpenAI
from engenharia_dados.extracao.pii import mascarar_pii
from engenharia_dados.extracao.validador_entrada import validar_entrada_multiformato
from engenharia_dados.identidade.contratos_chunking import ChunkingConfig


def _gerar_pdf_textual_multibloco() -> bytes:
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((72, 72), "CAPITULO I - DISPOSICOES GERAIS", fontsize=11)
    page.insert_text(
        (72, 100),
        "Art. 1 O processo de matricula escolar na rede estadual de Mato Grosso segue este regulamento.",
        fontsize=11,
    )
    page.insert_text((72, 130), " ", fontsize=11)
    page.insert_text(
        (72, 160),
        "Art. 2 Os documentos obrigatorios incluem certidao, comprovante de residencia e historico escolar.",
        fontsize=11,
    )
    page.insert_text((72, 190), " ", fontsize=11)
    page.insert_text(
        (72, 220),
        "Paragrafo unico. Casos omissos serao encaminhados a DRE responsavel pelo municipio.",
        fontsize=11,
    )
    dados = doc.tobytes()
    doc.close()
    return dados


def _gerar_pdf_digitalizado_sem_texto() -> bytes:
    doc = pymupdf.open()
    page = doc.new_page()
    page.draw_rect(pymupdf.Rect(50, 50, 300, 150), color=(0, 0, 0), fill=(0.9, 0.9, 0.9))
    dados = doc.tobytes()
    doc.close()
    return dados


def _gerar_docx_com_tabela() -> bytes:
    documento = docx.Document()
    documento.add_heading("Art. 1 Requerimento de Transferencia", level=1)
    documento.add_paragraph("Solicitante CPF 123.456.789-01 solicita vaga em Cuiaba.")
    tabela = documento.add_table(rows=2, cols=2)
    tabela.cell(0, 0).text = "Estudante"
    tabela.cell(0, 1).text = "Contato"
    tabela.cell(1, 0).text = "Joao Silva"
    tabela.cell(1, 1).text = "joao.pessoal@gmail.com / (65) 99999-8888"
    buf = BytesIO()
    documento.save(buf)
    return buf.getvalue()


def _gerar_xlsx_com_pii() -> bytes:
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Matriculas"
    ws.append(["Aluno", "CPF", "Email"])
    ws.append(["Maria Souza", "111.222.333-44", "maria@gmail.com"])
    buf = BytesIO()
    wb.save(buf)
    return buf.getvalue()


def test_pdf_com_tabela_preserva_servicos_e_pagina() -> None:
    arquivo = Path(__file__).resolve().parents[1] / "documentos desafio" / "SEDUC_situacao_problema.pdf"
    resultado = extrair_conteudo_multiformato(arquivo.name, arquivo.read_bytes(), "pdf_textual")
    assert resultado.tabelas[0]["pagina"] == 1
    linhas = resultado.tabelas[0]["linhas"]
    assert {f"SED{i:02}" for i in range(1, 11)} <= {linha[0].strip() for linha in linhas}


@pytest.mark.parametrize(("formato", "dados"), [
    ("csv", b"escola,municipio\nA,Cuiaba,extra"),
    ("csv", b"escola,municipio\nA"),
    ("csv", b"escola,escola\nA,B"),
    ("json", b'{"aluno":{"ano":2026,"ano":2027}}'),
    ("json", b'{"ano":NaN}'),
])
def test_estrutura_invalida_nao_perde_dados_silenciosamente(formato, dados):
    with pytest.raises(ValueError):
        extrair_conteudo_multiformato("dados." + formato, dados, formato)


def test_datas_da_planilha_sao_serializaveis():
    wb = openpyxl.Workbook()
    wb.active.append(["data"])
    wb.active.append([datetime(2026, 12, 16, 10, 30)])
    buf = BytesIO()
    wb.save(buf)
    resultado = extrair_conteudo_multiformato("datas.xlsx", buf.getvalue(), "xlsx")
    assert resultado.tabelas[0]["registros"][0]["dados"]["data"] == "2026-12-16T10:30:00"


def test_extracao_txt_csv_xlsx_docx_json_mascara_pii_em_texto_e_tabelas() -> None:
    # 1. TXT
    txt_bytes = b"Art. 1 Pedido\nContato: cidadao@gmail.com CPF 123.456.789-01"
    meta_txt = validar_entrada_multiformato("pedido.txt", txt_bytes)
    res_txt = extrair_conteudo_multiformato("pedido.txt", txt_bytes, meta_txt.formato_detectado, mascarar_pii_nos_elementos=True)
    assert res_txt.pii_detectado is True
    assert "123.456.789-01" not in res_txt.texto_consolidado
    assert "cidadao@gmail.com" not in res_txt.texto_consolidado

    # 2. CSV — verifica mascaramento tambem em dados_tabela_json e tabelas
    csv_bytes = b"nome,cpf,email\nAna,987.654.321-00,ana.privado@gmail.com\n"
    meta_csv = validar_entrada_multiformato("alunos.csv", csv_bytes)
    res_csv = extrair_conteudo_multiformato("alunos.csv", csv_bytes, meta_csv.formato_detectado, mascarar_pii_nos_elementos=True)
    assert res_csv.pii_detectado is True
    assert "987.654.321-00" not in str(res_csv.tabelas)
    assert "ana.privado@gmail.com" not in str(res_csv.tabelas)
    assert all("987.654.321-00" not in str(el.dados_tabela_json) for el in res_csv.elementos)

    # 3. XLSX — verifica mascaramento em dados_tabela_json e tabelas
    xlsx_bytes = _gerar_xlsx_com_pii()
    meta_xlsx = validar_entrada_multiformato("planilha.xlsx", xlsx_bytes)
    res_xlsx = extrair_conteudo_multiformato("planilha.xlsx", xlsx_bytes, meta_xlsx.formato_detectado, mascarar_pii_nos_elementos=True)
    assert res_xlsx.pii_detectado is True
    assert "111.222.333-44" not in str(res_xlsx.tabelas)
    assert "maria@gmail.com" not in str(res_xlsx.tabelas)
    assert all("111.222.333-44" not in str(el.dados_tabela_json) for el in res_xlsx.elementos)

    # 4. DOCX — paragrafos + tabela com PII mascarado
    docx_bytes = _gerar_docx_com_tabela()
    meta_docx = validar_entrada_multiformato("requerimento.docx", docx_bytes)
    res_docx = extrair_conteudo_multiformato("requerimento.docx", docx_bytes, meta_docx.formato_detectado, mascarar_pii_nos_elementos=True)
    assert res_docx.pii_detectado is True
    assert len(res_docx.tabelas) == 1
    assert "123.456.789-01" not in res_docx.texto_consolidado
    assert "joao.pessoal@gmail.com" not in str(res_docx.tabelas)
    assert "99999-8888" not in str(res_docx.tabelas)

    # 5. JSON — mascaramento em objeto_json e tabelas
    json_bytes = b'{"solicitante": "Carlos", "cpf": "555.666.777-88", "email": "carlos@gmail.com"}'
    meta_json = validar_entrada_multiformato("dados.json", json_bytes)
    res_json = extrair_conteudo_multiformato("dados.json", json_bytes, meta_json.formato_detectado, mascarar_pii_nos_elementos=True)
    assert res_json.pii_detectado is True
    assert "555.666.777-88" not in str(res_json.tabelas)
    assert "carlos@gmail.com" not in str(res_json.elementos[0].dados_tabela_json)


def test_pdf_textual_e_html_multibloco_nao_causam_ambiguidade_estrutural_no_rf05() -> None:
    pdf_bytes = _gerar_pdf_textual_multibloco()
    meta_pdf = validar_entrada_multiformato("portaria.pdf", pdf_bytes)
    assert meta_pdf.formato_detectado == "pdf_textual"
    res_pdf = extrair_conteudo_multiformato("portaria.pdf", pdf_bytes, "pdf_textual")
    assert len(res_pdf.elementos) >= 2

    html_bytes = (
        b"<html><body><main><h1>Portaria Matricula</h1>"
        b"<p>Primeiro paragrafo sobre inscricao escolar em Mato Grosso.</p>"
        b"<p>Segundo paragrafo sobre prazos e confirmacao de vaga.</p>"
        b"<p>Terceiro paragrafo sobre transferencia entre escolas estaduais.</p>"
        b"</main></body></html>"
    )
    res_html = extrair_conteudo_multiformato("pagina.html", html_bytes, "html")
    assert len(res_html.elementos) >= 3

    engine = criar_engine_dados("sqlite:///:memory:")
    criar_tabelas_dados(engine)
    fabrica = criar_fabrica_sessao_dados(engine)
    try:
        with fabrica() as sessao:
            repo_cat = RepositorioCatalogo(sessao)
            repo_est = RepositorioAcervoEstruturado(sessao)
            for codigo, formato, res in (("PDF-AMB", "pdf", res_pdf), ("HTML-AMB", "html", res_html)):
                fonte = repo_cat.upsert_fonte(
                    codigo_documento=codigo,
                    titulo=f"Teste {codigo}",
                    orgao="SEDUC-MT",
                    tipo="Portaria",
                    formato=formato,
                    servicos_relacionados=["SED01"],
                )
                versao, _ = repo_cat.registrar_versao_documento(
                    fonte=fonte,
                    sha256=f"{codigo.lower():0<64}"[:64],
                    caminho_silo=f"s3a://bronze/acervo/{codigo}/doc.{formato}",
                    tamanho_bytes=1234,
                    metodo_extracao=res.metodo_extracao,
                )
                repo_est.salvar_elementos_idempotente(
                    versao,
                    [
                        {
                            "ordem": el.ordem,
                            "tipo_elemento": el.tipo_elemento,
                            "secao_hierarquia": el.secao_hierarquia,
                            "pagina": el.pagina,
                            "linha_inicio": el.linha_inicio,
                            "linha_fim": el.linha_fim,
                            "conteudo_texto": el.conteudo_texto,
                            "dados_tabela_json": el.dados_tabela_json,
                            "elemento_hash": el.elemento_hash,
                            "metadados_origem": el.metadados_origem,
                        }
                        for el in res.elementos
                    ],
                )
                sessao.flush()
                entradas = construir_elementos_chunking(sessao, versao.id, config=ChunkingConfig())
                assert len(entradas) == len(res.elementos)
    finally:
        engine.dispose()


def test_pdf_digitalizado_respeita_provider_openai_e_trata_tesseract_ausente() -> None:
    pdf_img = _gerar_pdf_digitalizado_sem_texto()
    meta = validar_entrada_multiformato("scan.pdf", pdf_img)
    assert meta.formato_detectado == "pdf_digitalizado"

    cfg_openai = ConfiguracaoDados(
        url_banco="sqlite:///:memory:",
        openai_api_key="sk-teste-ocr",
        extraction_ocr_provider="openai",
    )
    resposta_fake = RespostaOpenAI(
        conteudo="Texto extraido via Vision CPF 123.456.789-01",
        modelo="gpt-4o-mini",
        versao_prompt="ocr-v1",
        duracao_ms=42,
    )
    with patch(
        "engenharia_dados.extracao.openai_adaptador.AdaptadorOpenAI.ocr_imagem_pagina",
        return_value=resposta_fake,
    ) as mock_vision:
        res = extrair_conteudo_multiformato(
            "scan.pdf",
            pdf_img,
            "pdf_digitalizado",
            mascarar_pii_nos_elementos=True,
            config=cfg_openai,
        )
    assert mock_vision.call_count == 1
    assert res.metodo_extracao == "openai_vision"
    assert res.modelo_utilizado == "gpt-4o-mini"
    assert "[CPF_MASCARADO]" in res.texto_consolidado
    assert "123.456.789-01" not in res.texto_consolidado

    # Em modo auto, se pytesseract falhar sem chave OpenAI, nao derruba o processo e registra aviso
    cfg_auto = ConfiguracaoDados(
        url_banco="sqlite:///:memory:",
        openai_api_key=None,
        extraction_ocr_provider="auto",
    )
    with patch("pytesseract.image_to_string", side_effect=RuntimeError("tesseract nao instalado")):
        res_auto = extrair_conteudo_multiformato("scan.pdf", pdf_img, "pdf_digitalizado", config=cfg_auto)
    assert res_auto.elementos == []
    assert any("OCR local indisponível" in aviso for aviso in res_auto.avisos)


def test_audio_openai_e_local_windows_safe_limpa_temporario() -> None:
    wav_fake = b"RIFF\x24\x00\x00\x00WAVEfmt "
    meta = validar_entrada_multiformato("recado.wav", wav_fake)
    assert meta.formato_detectado == "audio"

    # Via OpenAI Whisper
    cfg_openai = ConfiguracaoDados(
        url_banco="sqlite:///:memory:",
        openai_api_key="sk-teste-audio",
        extraction_audio_provider="openai",
    )
    resp_audio = RespostaOpenAI(
        conteudo="Quero transferir meu filho, meu email e mae@gmail.com",
        modelo="whisper-1",
        versao_prompt="audio-v1",
        duracao_ms=55,
    )
    with patch(
        "engenharia_dados.extracao.openai_adaptador.AdaptadorOpenAI.transcrever_audio",
        return_value=resp_audio,
    ):
        res_api = extrair_conteudo_multiformato(
            "recado.wav",
            wav_fake,
            "audio",
            mascarar_pii_nos_elementos=True,
            config=cfg_openai,
        )
    assert res_api.metodo_extracao == "openai_whisper"
    assert "[EMAIL_MASCARADO]" in res_api.texto_consolidado

    # Via faster_whisper local: verifica que arquivo temporario e fechado antes do transcribe e removido depois
    caminhos_vistos: list[Path] = []

    class _FakeWhisper:
        def transcribe(self, caminho: str, language: str = "pt"):
            p = Path(caminho)
            caminhos_vistos.append(p)
            assert p.exists()
            assert p.read_bytes() == wav_fake
            return [SimpleNamespace(text="Preciso de historico escolar")], None

    cfg_local = ConfiguracaoDados(
        url_banco="sqlite:///:memory:",
        openai_api_key=None,
        extraction_audio_provider="local",
    )
    with patch("engenharia_dados.extracao.extratores._obter_whisper_local", return_value=_FakeWhisper()):
        res_local = extrair_conteudo_multiformato("recado.wav", wav_fake, "audio", config=cfg_local)

    assert res_local.metodo_extracao == "faster_whisper_local"
    assert "historico escolar" in res_local.texto_consolidado
    assert len(caminhos_vistos) == 1
    assert not caminhos_vistos[0].exists()


def test_mascarar_pii_preserva_institucional_quando_solicitado() -> None:
    texto = "Duvidas: ouvidoria@seduc.mt.gov.br ou (65) 3613-6300. Cidadao: cpf 123.456.789-01 pessoal@gmail.com"
    inst = mascarar_pii(texto, preservar_institucional=True)
    assert "ouvidoria@seduc.mt.gov.br" in inst.texto_mascarado
    assert "123.456.789-01" not in inst.texto_mascarado
    assert "pessoal@gmail.com" not in inst.texto_mascarado

    somente_oficial = mascarar_pii("Fale com matricula@seduc.mt.gov.br", preservar_institucional=True)
    assert somente_oficial.pii_detectado is False


@pytest.mark.parametrize(("nome", "conteudo"), [
    ("arquivo.docx", b"texto"),
    ("arquivo.xlsx", b"PK\x03\x04texto"),
    ("arquivo.mp3", b"texto"),
    ("arquivo.json", b"{invalido"),
    ("arquivo.csv", b"a,b\n1,2,3"),
    ("arquivo.html", b"texto"),
])
def test_validacao_rejeita_conteudo_incompativel_com_extensao(nome, conteudo):
    with pytest.raises(ValueError):
        validar_entrada_multiformato(nome, conteudo)


def test_audio_webm_real_validado_e_decodificado_com_pyav(tmp_path: Path) -> None:
    from io import BytesIO
    import av
    import faster_whisper.audio as fw_audio
    import faster_whisper.transcribe as fw_transcribe
    from engenharia_dados.extracao.extratores import _compatibilizar_faster_whisper

    buf = BytesIO()
    c = av.open(buf, "w", format="webm")
    s = c.add_stream("libopus", rate=48000)
    frame = av.AudioFrame(format="s16", layout="mono", samples=960)
    frame.sample_rate = 48000
    for pkt in s.encode(frame):
        c.mux(pkt)
    for pkt in s.encode(None):
        c.mux(pkt)
    c.close()
    webm_bytes = buf.getvalue()

    meta = validar_entrada_multiformato("Gravacao 16-12-2026 22-30-00.webm", webm_bytes)
    assert meta.formato_detectado == "audio"
    assert meta.extensao == ".webm"

    # Tambem aceita WebM/Matroska com DocType alem dos primeiros 64 bytes
    cabecalho_extendido = b"\x1a\x45\xdf\xa3" + (b"\x00" * 120) + b"matroska"
    assert validar_entrada_multiformato("rec.webm", cabecalho_extendido).formato_detectado == "audio"

    webm_file = tmp_path / "rec.webm"
    webm_file.write_bytes(webm_bytes)
    _compatibilizar_faster_whisper()
    samples = fw_audio.decode_audio(str(webm_file))
    assert len(samples) > 0
    assert str(samples.dtype) == "float32"
    assert fw_transcribe.decode_audio is fw_audio.decode_audio
