# Coletores e preparadores de dados para os jobs Apache Spark (INEP Censo 2025 e CKAN Convenios)
import csv
from io import StringIO
from pathlib import Path
import time
from typing import Any
from uuid import uuid4
import zipfile

from sqlalchemy.orm import Session

from engenharia_dados.banco.repositorios_dados import RepositorioPipelineAuditoria
from engenharia_dados.configuracao_dados import ConfiguracaoDados, carregar_configuracao_dados
from engenharia_dados.storage.silo_cliente import (
    ProtocoloStorage,
    calcular_sha256_arquivo,
    calcular_sha256_bytes,
)

URL_INEP_CENSO_2025_HTTP = (
    "http://download.inep.gov.br/dados_abertos/microdados_censo_escolar_2025_.zip"
)


def _parse_valor_br(valor: str | None) -> float:
    if not valor:
        return 0.0
    limpo = valor.strip().replace(".", "").replace(",", ".")
    try:
        return float(limpo)
    except ValueError:
        return 0.0


def baixar_e_extrair_inep_2025(
    sessao: Session,
    storage: ProtocoloStorage,
    diretorio_trabalho: Path,
    *,
    url_zip: str = URL_INEP_CENSO_2025_HTTP,
    forcar_redownload: bool = False,
    config: ConfiguracaoDados | None = None,
) -> dict[str, Any]:
    """Baixa ZIP do Censo Escolar INEP 2025, salva ZIP na Landing e CSV MT na Bronze do Silo (idempotente)."""
    import shutil
    import urllib.request

    cfg = config or carregar_configuracao_dados()
    batch_id = f"inep-dl-{uuid4().hex[:8]}"
    inicio = time.monotonic()
    repo_aud = RepositorioPipelineAuditoria(sessao)

    # Idempotencia cloud-first: se o CSV MT 2025 ja esta na Bronze do Silo, evita redownload de 537 MB
    if not forcar_redownload and hasattr(storage, "_s3"):
        try:
            existentes = storage._s3.list_objects_v2(  # type: ignore[attr-defined]
                Bucket=cfg.bucket_bronze,
                Prefix="inep/2025/",
            ).get("Contents", [])
            csv_existente = next(
                (
                    obj
                    for obj in sorted(existentes, key=lambda o: o["LastModified"], reverse=True)
                    if str(obj.get("Key", "")).endswith("censo_escolar_2025_mt_estadual.csv")
                ),
                None,
            )
            if csv_existente is not None:
                uri_bronze = f"s3a://{cfg.bucket_bronze}/{csv_existente['Key']}"
                duracao_ms = int((time.monotonic() - inicio) * 1000)
                repo_aud.registrar_execucao(
                    batch_id=batch_id,
                    pipeline_nome="coletar_inep_2025",
                    ferramenta="python",
                    etapa="landing_e_bronze",
                    status="concluida",
                    registros_lidos=0,
                    registros_gravados=0,
                    registros_duplicados_ignorados=1,
                    duracao_ms=duracao_ms,
                    detalhes={"bronze_uri": uri_bronze, "cache_silo": True},
                )
                return {
                    "batch_id": batch_id,
                    "status": "ja_em_bronze",
                    "bronze_uri": uri_bronze,
                }
        except Exception:
            pass

    diretorio_trabalho.mkdir(parents=True, exist_ok=True)
    caminho_zip = diretorio_trabalho / "microdados_censo_escolar_2025.zip"
    caminho_csv_mt = diretorio_trabalho / "censo_escolar_2025_mt_estadual.csv"

    try:
        if not caminho_zip.exists() or not zipfile.is_zipfile(caminho_zip):
            caminho_tmp = caminho_zip.with_suffix(".zip.part")
            ultimo_erro: Exception | None = None
            for tentativa in range(1, 4):
                try:
                    req = urllib.request.Request(
                        url_zip,
                        headers={
                            "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36",
                            "Accept": "*/*",
                            "Connection": "close",
                        },
                    )
                    with (
                        urllib.request.urlopen(req, timeout=120) as resp,
                        caminho_tmp.open("wb") as out,
                    ):
                        shutil.copyfileobj(resp, out, length=1024 * 1024)
                    if zipfile.is_zipfile(caminho_tmp):
                        caminho_tmp.replace(caminho_zip)
                        ultimo_erro = None
                        break
                    raise zipfile.BadZipFile("Arquivo ZIP baixado do INEP esta incompleto.")
                except Exception as exc:
                    ultimo_erro = exc
                    caminho_tmp.unlink(missing_ok=True)
                    if tentativa < 3:
                        time.sleep(2 * tentativa)
            if ultimo_erro is not None:
                raise ultimo_erro

        sha_zip = calcular_sha256_arquivo(caminho_zip)
        storage.enviar_se_ausente(
            cfg.bucket_landing,
            f"inep/2025/{sha_zip}/microdados_censo_escolar_2025.zip",
            caminho_zip.read_bytes(),
            sha256_esperado=sha_zip,
            content_type="application/zip",
        )

        total_nacional = 0
        total_mt_estadual = 0
        with zipfile.ZipFile(caminho_zip, "r") as zf:
            nomes_csv = [n for n in zf.namelist() if n.lower().endswith(".csv")]
            nome_escola = next(
                (n for n in nomes_csv if "tabela_escola" in n.lower()),
                None,
            ) or max(nomes_csv, key=lambda n: zf.getinfo(n).file_size)
            nome_matricula = next(
                (n for n in nomes_csv if "tabela_matricula" in n.lower()),
                None,
            )
            nome_docente = next(
                (n for n in nomes_csv if "tabela_docente" in n.lower()),
                None,
            )

            linhas_escola: list[list[str]] = []
            with zf.open(nome_escola, "r") as raw_in:
                cabecalho_str = raw_in.readline().decode("latin-1")
                cols_escola = [c.strip() for c in cabecalho_str.rstrip("\r\n").split(";")]
                idx_uf = cols_escola.index("CO_UF")
                idx_dep = cols_escola.index("TP_DEPENDENCIA")
                idx_ent = cols_escola.index("CO_ENTIDADE")
                entidades_mt: set[str] = set()

                for linha_bytes in raw_in:
                    total_nacional += 1
                    linha_str = linha_bytes.decode("latin-1", errors="replace").rstrip("\r\n")
                    partes = linha_str.split(";")
                    if len(partes) > max(idx_uf, idx_dep, idx_ent):
                        if partes[idx_uf].strip() == "51" and partes[idx_dep].strip() == "2":
                            linhas_escola.append(partes)
                            entidades_mt.add(partes[idx_ent].strip())
                            total_mt_estadual += 1

            def _indexar_por_entidade(
                nome_membro: str | None, campos: tuple[str, ...]
            ) -> dict[str, dict[str, str]]:
                if not nome_membro or not entidades_mt:
                    return {}
                mapa: dict[str, dict[str, str]] = {}
                with zf.open(nome_membro, "r") as raw_sub:
                    hdr = [c.strip() for c in raw_sub.readline().decode("latin-1").rstrip("\r\n").split(";")]
                    if "CO_ENTIDADE" not in hdr:
                        return {}
                    pos_ent = hdr.index("CO_ENTIDADE")
                    pos_uf = hdr.index("CO_UF") if "CO_UF" in hdr else -1
                    posicoes = {c: hdr.index(c) for c in campos if c in hdr}
                    for raw_line in raw_sub:
                        partes = raw_line.decode("latin-1", errors="replace").rstrip("\r\n").split(";")
                        if len(partes) <= pos_ent:
                            continue
                        if pos_uf >= 0 and partes[pos_uf].strip() != "51":
                            continue
                        ent = partes[pos_ent].strip()
                        if ent in entidades_mt:
                            mapa[ent] = {c: (partes[p].strip() if len(partes) > p else "0") for c, p in posicoes.items()}
                return mapa

            campos_mat = ("QT_MAT_BAS", "QT_MAT_FUND", "QT_MAT_MED", "QT_MAT_EJA", "QT_MAT_ESP", "QT_MAT_BAS_INT")
            campos_doc = ("QT_DOC_BAS",)
            matriculas_mt = _indexar_por_entidade(nome_matricula, campos_mat)
            docentes_mt = _indexar_por_entidade(nome_docente, campos_doc)

            extras_cols = [c for c in ("QT_MAT_BAS", "QT_MAT_FUND", "QT_MAT_MED", "QT_MAT_EJA", "QT_MAT_ESP", "QT_DOC_BAS", "IN_TEMPO_INTEGRAL") if c not in cols_escola]
            with caminho_csv_mt.open("w", encoding="latin-1", newline="") as out_csv:
                escritor = csv.writer(out_csv, delimiter=";", lineterminator="\n")
                escritor.writerow(cols_escola + extras_cols)
                for partes in linhas_escola:
                    ent = partes[idx_ent].strip()
                    mat = matriculas_mt.get(ent, {})
                    doc = docentes_mt.get(ent, {})
                    vals_extra = {
                        "QT_MAT_BAS": mat.get("QT_MAT_BAS", "0") or "0",
                        "QT_MAT_FUND": mat.get("QT_MAT_FUND", "0") or "0",
                        "QT_MAT_MED": mat.get("QT_MAT_MED", "0") or "0",
                        "QT_MAT_EJA": mat.get("QT_MAT_EJA", "0") or "0",
                        "QT_MAT_ESP": mat.get("QT_MAT_ESP", "0") or "0",
                        "QT_DOC_BAS": doc.get("QT_DOC_BAS", "0") or "0",
                        "IN_TEMPO_INTEGRAL": "1" if int(mat.get("QT_MAT_BAS_INT") or 0) > 0 else "0",
                    }
                    escritor.writerow(partes + [vals_extra[c] for c in extras_cols])

        bytes_mt = caminho_csv_mt.read_bytes()
        sha_mt = calcular_sha256_bytes(bytes_mt)
        arm_bronze = storage.enviar_se_ausente(
            cfg.bucket_bronze,
            f"inep/2025/{sha_mt}/censo_escolar_2025_mt_estadual.csv",
            bytes_mt,
            sha256_esperado=sha_mt,
            content_type="text/csv",
        )

        duracao_ms = int((time.monotonic() - inicio) * 1000)
        repo_aud.registrar_execucao(
            batch_id=batch_id,
            pipeline_nome="coletar_inep_censo_2025",
            ferramenta="python",
            etapa="landing_e_bronze",
            status="concluida",
            registros_lidos=total_nacional,
            registros_gravados=total_mt_estadual,
            duracao_ms=duracao_ms,
            detalhes={"bronze_uri": arm_bronze.uri_s3, "csv_local": str(caminho_csv_mt)},
        )
        return {
            "batch_id": batch_id,
            "total_nacional": total_nacional,
            "total_mt_estadual": total_mt_estadual,
            "csv_mt": str(caminho_csv_mt),
            "bronze_uri": arm_bronze.uri_s3,
        }
    except Exception as exc:
        repo_aud.enviar_para_dlq(
            batch_id=batch_id,
            fonte="inep_censo_2025",
            caminho_bruto=url_zip,
            etapa_falha="download_ou_extracao_inep",
            tipo_erro=type(exc).__name__,
            mensagem_erro=str(exc),
        )
        raise


def preparar_convenios_ckan_para_spark(
    storage: ProtocoloStorage,
    *,
    config: ConfiguracaoDados | None = None,
) -> dict[str, Any]:
    """Extrai linhas da SEDUC-MT do CSV de Convenios CKAN na Bronze e grava CSV normalizado no Silo."""
    cfg = config or carregar_configuracao_dados()
    objs = storage._s3.list_objects_v2(  # type: ignore[attr-defined]
        Bucket=cfg.bucket_bronze, Prefix="ckan_mt/recursos/consulta-de-convenios-e-acordos/"
    ).get("Contents", [])
    if not objs:
        return {"total": 0, "bronze_uri": None}

    linhas_norm: list[dict[str, Any]] = []

    for obj in objs:
        if not obj["Key"].endswith(".csv"):
            continue
        conteudo = storage.ler_bytes(cfg.bucket_bronze, obj["Key"])
        storage.enviar_se_ausente(
            cfg.bucket_landing,
            f"ckan_mt/{Path(obj['Key']).name}",
            conteudo,
        )
        texto = conteudo.decode("latin-1", errors="replace")
        for row in csv.DictReader(StringIO(texto)):
            orgao = (row.get("órgão") or row.get("orgao") or "").upper()
            if "EDUC" not in orgao and "SEDUC" not in orgao:
                continue
            numero = (row.get("número") or row.get("numero") or "").strip()
            ano = 2024
            if "-" in numero:
                try:
                    ano = int(numero.split("-")[-1])
                except ValueError:
                    ano = 2024
            linhas_norm.append(
                {
                    "exercicio": ano,
                    "uo": "14101",
                    "tipo_movimento": "convenio",
                    "programa": "Convenios e Acordos SEDUC-MT",
                    "acao": (row.get("convenente") or "")[:180],
                    "documento_numero": numero,
                    "valor_planejado": _parse_valor_br(row.get("valor total")),
                    "valor_empenhado": _parse_valor_br(row.get("valor concedente")),
                    "valor_pago": _parse_valor_br(row.get("valor transferido")),
                }
            )

    buf = StringIO()
    campos = [
        "exercicio",
        "uo",
        "tipo_movimento",
        "programa",
        "acao",
        "documento_numero",
        "valor_planejado",
        "valor_empenhado",
        "valor_pago",
    ]
    writer = csv.DictWriter(buf, fieldnames=campos, delimiter=";")
    writer.writeheader()
    writer.writerows(linhas_norm)
    payload = buf.getvalue().encode("utf-8")
    sha = calcular_sha256_bytes(payload)
    arm = storage.enviar_se_ausente(
        cfg.bucket_bronze,
        f"orcamento/{sha}/convenios_seduc_normalizado.csv",
        payload,
        sha256_esperado=sha,
        content_type="text/csv",
    )
    return {"total": len(linhas_norm), "bronze_uri": arm.uri_s3}
