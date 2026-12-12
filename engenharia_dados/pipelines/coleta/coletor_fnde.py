# Coletor resiliente e idempotente dos paineis/bases abertas do FNDE (Antonieta de Barros e OData) para Mato Grosso / SEDUC-MT
import csv
import gzip
import io
import json
import tempfile
import time
import zipfile
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.parse import quote
from uuid import uuid4

from sqlalchemy.orm import Session

from engenharia_dados.banco.repositorios_dados import (
    RepositorioGold,
    RepositorioPipelineAuditoria,
)
from engenharia_dados.configuracao_dados import ConfiguracaoDados, carregar_configuracao_dados
from engenharia_dados.extracao.pii import mascarar_pii
from engenharia_dados.storage.silo_cliente import (
    ProtocoloStorage,
    calcular_sha256_arquivo,
    calcular_sha256_bytes,
)

CNPJ_SEDUC_MT = "03507415000810"
BASE_ANTONIETA_API = "https://www.fnde.gov.br/plataforma-antonieta-de-barros-api"
URL_PNAE_ODATA = (
    "https://www.fnde.gov.br/olinda-ide/servico/PNAE_Recursos_Repassados_Pck_3"
    "/versao/v1/odata/RecursosRepassados"
)


@dataclass(frozen=True)
class ProdutoFndeConfig:
    produto_id: int
    nome_dataset: str
    programa: str
    grupo_destino: str  # "repasses" | "siope" | "fundeb"
    filtro_mt_seduc: Callable[[dict[str, str]], bool]
    padrao_prioritario: bool = True


def _limpar_cnpj(valor: str | None) -> str:
    return "".join(ch for ch in (valor or "") if ch.isdigit())


def _eh_seduc_ou_estadual(valor: str | None, cnpj: str | None = None) -> bool:
    if _limpar_cnpj(cnpj) == CNPJ_SEDUC_MT:
        return True
    texto = (valor or "").upper()
    return (
        "ESTADUAL" in texto
        or "GOVERNO DO ESTADO" in texto
        or "SECRETARIA DE ESTADO DE EDUC" in texto
        or "SECRETARIA DE EDUCACAO DO ESTADO" in texto
    )


def _filtro_fundeb_2025(row: dict[str, str]) -> bool:
    return (row.get("sg_uf") or "").strip().upper() == "MT" and _eh_seduc_ou_estadual(
        row.get("esfera_administrativa")
    )


def _filtro_sal_edu(row: dict[str, str]) -> bool:
    uf = (row.get("sg_uf") or "").strip().upper()
    esfera_cod = (row.get("co_esfera_adm") or "").strip()
    return uf == "MT" and (
        esfera_cod == "1" or _eh_seduc_ou_estadual(row.get("ds_esfera_adm"), None)
    )


def _filtro_pnae_repasses(row: dict[str, str]) -> bool:
    return (row.get("UF") or "").strip().upper() == "MT" and _eh_seduc_ou_estadual(
        row.get("Entidade_Responsavel"), row.get("CNPJ_Responsavel")
    )


def _filtro_pnae_demo(row: dict[str, str]) -> bool:
    return (row.get("UF") or "").strip().upper() == "MT" and _eh_seduc_ou_estadual(
        row.get("no_razao_social"), row.get("CNPJ")
    )


def _filtro_pnae_nutri(row: dict[str, str]) -> bool:
    return (row.get("SG_UF") or "").strip().upper() == "MT" and _eh_seduc_ou_estadual(
        row.get("NO_ESFERA_ADM")
    )


def _filtro_pnate(row: dict[str, str]) -> bool:
    return (row.get("sigla_uf") or "").strip().upper() == "MT" and _eh_seduc_ou_estadual(
        row.get("entidade_executora"), row.get("cnpj")
    )


def _filtro_pdde_exec(row: dict[str, str]) -> bool:
    return (row.get("SG_UF") or "").strip().upper() == "MT" and _eh_seduc_ou_estadual(
        row.get("NO_ESFERA_ADM")
    )


def _filtro_pdde_saldos(row: dict[str, str]) -> bool:
    return (row.get("uf") or "").strip().upper() == "MT" and _eh_seduc_ou_estadual(
        row.get("esfera_administrativa")
    )


def _filtro_pdde_pc(row: dict[str, str]) -> bool:
    return (row.get("sg_uf") or "").strip().upper() == "MT" and _eh_seduc_ou_estadual(
        row.get("esfera"), row.get("CNPJ_EEX")
    )


def _filtro_caminho_sigarp(row: dict[str, str]) -> bool:
    return (row.get("SG_UF_ENTIDADE") or "").strip().upper() == "MT" and _eh_seduc_ou_estadual(
        row.get("NO_RAZAO_ENTIDADE"), row.get("NU_CNPJ_ENTIDADE")
    )


def _filtro_siope(row: dict[str, str]) -> bool:
    uf = (row.get("SIG_UF") or row.get("sig_uf") or "").strip().upper()
    tipo = (row.get("TIPO") or row.get("tipo") or "").strip()
    return uf == "MT" and _eh_seduc_ou_estadual(tipo)


def _filtro_siope_comp(row: dict[str, str]) -> bool:
    uf = (row.get("SIG_UF") or "").strip().upper()
    cod_muni = (row.get("COD_MUNI") or "").strip()
    return uf == "MT" and cod_muni == ""


PRODUTOS_FNDE_SEDUC_MT: tuple[ProdutoFndeConfig, ...] = (
    ProdutoFndeConfig(36, "fundeb_matriculas_2025", "FUNDEB", "fundeb", _filtro_fundeb_2025),
    ProdutoFndeConfig(86, "salario_educacao_matriculas", "SALARIO_EDUCACAO", "repasses", _filtro_sal_edu),
    ProdutoFndeConfig(87, "salario_educacao_quota_ente", "SALARIO_EDUCACAO", "repasses", _filtro_sal_edu),
    ProdutoFndeConfig(88, "salario_educacao_repasses_mensais", "SALARIO_EDUCACAO", "repasses", _filtro_sal_edu),
    ProdutoFndeConfig(82, "pnae_repasses_alunos_escolas", "PNAE", "repasses", _filtro_pnae_repasses),
    ProdutoFndeConfig(80, "pnae_demonstrativo_2013_2025", "PNAE", "repasses", _filtro_pnae_demo, False),
    ProdutoFndeConfig(29, "pnae_nutricionistas", "PNAE", "repasses", _filtro_pnae_nutri),
    ProdutoFndeConfig(56, "pnate_repasses", "PNATE", "repasses", _filtro_pnate),
    ProdutoFndeConfig(66, "pdde_execucao_publico", "PDDE", "repasses", _filtro_pdde_exec),
    ProdutoFndeConfig(67, "pdde_execucao_publico_2024", "PDDE", "repasses", _filtro_pdde_exec, False),
    ProdutoFndeConfig(70, "pdde_saldos_uex_publico", "PDDE", "repasses", _filtro_pdde_saldos),
    ProdutoFndeConfig(71, "pdde_saldos_uex_publico_2024", "PDDE", "repasses", _filtro_pdde_saldos, False),
    ProdutoFndeConfig(59, "pdde_prestacao_contas", "PDDE", "repasses", _filtro_pdde_pc),
    ProdutoFndeConfig(40, "caminho_escola_sigarp", "CAMINHO_ESCOLA", "repasses", _filtro_caminho_sigarp),
    ProdutoFndeConfig(16, "siope_despesa_funcao", "SIOPE", "siope", _filtro_siope),
    ProdutoFndeConfig(18, "siope_receita_total", "SIOPE", "siope", _filtro_siope, False),
    ProdutoFndeConfig(21, "siope_despesa_total", "SIOPE", "siope", _filtro_siope),
    ProdutoFndeConfig(84, "siope_despesa_total_2025", "SIOPE", "siope", _filtro_siope),
    ProdutoFndeConfig(23, "siope_info_complementares", "SIOPE", "siope", _filtro_siope_comp),
    ProdutoFndeConfig(54, "siope_indicadores", "SIOPE", "siope", _filtro_siope),
)


def _parse_float(valor: Any) -> float:
    if valor is None:
        return 0.0
    if isinstance(valor, (int, float)):
        return float(valor)
    texto = str(valor).strip()
    if not texto or texto.lower() in ("n/a", "null", "none", "-"):
        return 0.0
    if "," in texto and "." in texto:
        if texto.rfind(",") > texto.rfind("."):
            texto = texto.replace(".", "").replace(",", ".")
        else:
            texto = texto.replace(",", "")
    elif "," in texto:
        texto = texto.replace(",", ".")
    try:
        return float(texto)
    except ValueError:
        return 0.0


def _parse_int(valor: Any, default: int = 0) -> int:
    if valor is None:
        return default
    texto = str(valor).strip()
    if not texto or texto.lower() in ("n/a", "null", "none", "-"):
        return default
    try:
        return int(float(texto.replace(",", ".")))
    except ValueError:
        return default


def _sanitizar_dict_lgpd(dados: dict[str, Any]) -> dict[str, Any]:
    limpo: dict[str, Any] = {}
    for chave, valor in dados.items():
        if isinstance(valor, str):
            res = mascarar_pii(valor)
            limpo[chave] = res.texto_mascarado
        else:
            limpo[chave] = valor
    return limpo


def _iterar_linhas_arquivo_comprimido(caminho: Path) -> Iterator[dict[str, str]]:
    with caminho.open("rb") as fh:
        assinatura = fh.read(4)

    if assinatura[:2] == b"\x1f\x8b":
        with gzip.open(caminho, mode="rt", encoding="utf-8-sig", errors="replace", newline="") as gz:
            yield from csv.DictReader(gz, delimiter=";")
        return

    if assinatura[:2] == b"PK":
        with zipfile.ZipFile(caminho, mode="r") as zf:
            alvo = next(
                (n for n in zf.namelist() if n.lower().endswith((".txt", ".csv"))),
                None,
            )
            if alvo is None:
                return
            with zf.open(alvo, mode="r") as raw_member:
                wrapper = io.TextIOWrapper(raw_member, encoding="utf-8-sig", errors="replace", newline="")
                yield from csv.DictReader(wrapper, delimiter=";")
        return

    with caminho.open("r", encoding="utf-8-sig", errors="replace", newline="") as txt:
        yield from csv.DictReader(txt, delimiter=";")


def normalizar_registro_fnde_fundeb(
    row: dict[str, Any],
    *,
    produto_id: int = 36,
) -> dict[str, Any]:
    ano_censo = _parse_int(row.get("nu_ano_censo"))
    uf = str(row.get("sg_uf") or "MT").strip().upper()[:2]
    municipio = str(row.get("no_municipio_ge") or "").strip()[:150]
    esfera = str(row.get("esfera_administrativa") or "GOVERNO DO ESTADO").strip()[:80]
    tipo_rede = str(row.get("ds_tipo_rede_educacao") or "").strip()[:120] or None
    tipo_edu = str(row.get("ds_tipo_educacao") or "").strip()[:120] or None
    tipo_ens = str(row.get("ds_tipo_ensino") or "").strip()[:120] or None
    tipo_turma = str(row.get("ds_tipo_turma") or "").strip()[:120] or None
    carga = str(row.get("ds_tipo_carga_horaria") or "").strip()[:80] or None
    loc = str(row.get("ds_tipo_localizacao") or "").strip()[:60] or None
    qtd = round(_parse_float(row.get("qtd_matricula")), 2)

    chave_natural = calcular_sha256_bytes(
        f"{produto_id}|{ano_censo}|{uf}|{municipio}|{esfera}|{tipo_rede}|{tipo_edu}|{tipo_ens}|{tipo_turma}|{carga}|{loc}".encode()
    )
    payload = {
        "chave_natural": chave_natural,
        "produto_id": produto_id,
        "ano_censo": ano_censo,
        "uf": uf,
        "municipio": municipio,
        "esfera_administrativa": esfera,
        "tipo_rede": tipo_rede,
        "tipo_educacao": tipo_edu,
        "tipo_ensino": tipo_ens,
        "tipo_turma": tipo_turma,
        "carga_horaria": carga,
        "localizacao": loc,
        "qtd_matricula": qtd,
    }
    payload["row_hash"] = calcular_sha256_bytes(
        json.dumps(payload, sort_keys=True).encode("utf-8")
    )
    return payload


def normalizar_registro_fnde_siope(
    row: dict[str, Any],
    *,
    dataset_origem: str,
    produto_id: int | None = None,
) -> dict[str, Any]:
    exercicio = _parse_int(row.get("NUM_ANO") or row.get("num_ano"))
    periodo = _parse_int(row.get("NUM_PERI") or row.get("num_peri"))
    uf = str(row.get("SIG_UF") or row.get("sig_uf") or "MT").strip().upper()[:2]
    esfera = str(row.get("TIPO") or row.get("tipo") or "Estadual").strip()[:40]

    if "DES_SUBF" in row or "VAL_DESP_EMPE" in row:
        tipo_registro = "despesa_funcao"
        codigo_item = str(row.get("DES_SUBF") or row.get("NUM_ORDE") or "").strip()[:80] or None
        nome_item = f"Subfuncao {codigo_item or 'educacao'} (Ordem {row.get('NUM_ORDE') or '-'})"
        classificacao = "Funcao Educacao"
        v_empe = round(_parse_float(row.get("VAL_DESP_EMPE")), 2)
        v_liqu = round(_parse_float(row.get("VAL_DESP_LIQU")), 2)
        v_pago = round(_parse_float(row.get("VAL_DESP_PAGA")), 2)
        valor = v_pago
    elif "NOM_INDI" in row or "VAL_INDI" in row:
        tipo_registro = "indicador"
        codigo_item = str(row.get("COD_EXIB") or row.get("COD_INDI") or "").strip()[:80] or None
        nome_item = str(row.get("NOM_INDI") or "Indicador SIOPE").strip()[:400]
        classificacao = str(row.get("NOM_GRUP_INDI") or "").strip()[:120] or None
        valor = round(_parse_float(row.get("VAL_INDI")), 2)
        v_empe = v_liqu = v_pago = None
    else:
        tipo_registro = (
            "receita_total"
            if "receita" in dataset_origem
            else ("info_complementar" if "complementar" in dataset_origem else "despesa_total")
        )
        codigo_item = str(
            row.get("COD_EXIB_FORMATADO") or row.get("COD_EXIB") or row.get("COD_PAST") or ""
        ).strip()[:80] or None
        nome_item = str(row.get("NOM_ITEM") or row.get("NOM_PAST") or "Item SIOPE").strip()[:400]
        classificacao = str(row.get("NOM_COLU") or row.get("IDN_CLAS") or "").strip()[:120] or None
        valor = round(_parse_float(row.get("VAL_DECL")), 2)
        v_empe = v_liqu = v_pago = None

    chave_natural = calcular_sha256_bytes(
        f"{dataset_origem}|{exercicio}|{periodo}|{uf}|{esfera}|{tipo_registro}|{codigo_item or ''}|{nome_item}|{classificacao or ''}".encode()
    )
    payload = {
        "chave_natural": chave_natural,
        "dataset_origem": dataset_origem,
        "produto_id": produto_id,
        "exercicio": exercicio,
        "periodo": periodo,
        "uf": uf,
        "esfera": esfera,
        "tipo_registro": tipo_registro,
        "codigo_item": codigo_item,
        "nome_item": nome_item,
        "classificacao": classificacao,
        "valor": valor,
        "valor_empenhado": v_empe,
        "valor_liquidado": v_liqu,
        "valor_pago": v_pago,
    }
    payload["row_hash"] = calcular_sha256_bytes(
        json.dumps(payload, sort_keys=True).encode("utf-8")
    )
    return payload


def normalizar_registro_fnde_repasse(
    row: dict[str, Any],
    *,
    programa: str,
    dataset_origem: str,
    produto_id: int | None = None,
) -> dict[str, Any]:
    exercicio = _parse_int(
        row.get("AN_EXERCICIO")
        or row.get("Ano_Exercicio")
        or row.get("an_exercicio")
        or row.get("Ano")
        or row.get("ano_inicio_pregao")
        or row.get("fiscalYear")
    )
    if exercicio == 0 and row.get("data_arquivo"):
        exercicio = _parse_int(str(row["data_arquivo"])[:4])
    if exercicio == 0 and row.get("DT_CADASTRAMENTO"):
        exercicio = _parse_int(str(row["DT_CADASTRAMENTO"])[:4])
    if exercicio == 0:
        exercicio = 2025

    mes = _parse_int(row.get("nu_mes"), default=0) or None
    uf = str(
        row.get("SG_UF")
        or row.get("UF")
        or row.get("uf")
        or row.get("sigla_uf")
        or row.get("sg_uf")
        or row.get("SG_UF_ENTIDADE")
        or row.get("Estado")
        or "MT"
    ).strip().upper()[:2]
    esfera = str(
        row.get("NO_ESFERA_ADM")
        or row.get("ds_esfera_adm")
        or row.get("esfera_administrativa")
        or row.get("esfera")
        or row.get("Esfera_governo")
        or "Estadual"
    ).strip()[:60]
    cnpj = (
        _limpar_cnpj(
            row.get("CNPJ_Responsavel")
            or row.get("CNPJ")
            or row.get("cnpj")
            or row.get("CNPJ_EEX")
            or row.get("CNPJ_UEX")
            or row.get("NU_CNPJ_ENTIDADE")
            or row.get("nu_cgc_entidade")
        )[:20]
        or None
    )
    co_entidade = (
        str(row.get("CO_ESCOLA") or row.get("co_escola") or "").strip()[:20] or None
    )
    no_entidade = (
        str(
            row.get("NO_ESCOLA")
            or row.get("no_escola")
            or row.get("Entidade_Responsavel")
            or row.get("entidade_executora")
            or row.get("no_razao_social")
            or row.get("NO_RAZAO_ENTIDADE")
            or row.get("no_ente")
            or "SEDUC-MT"
        ).strip()[:250]
        or None
    )
    municipio = (
        str(
            row.get("NO_MUNICIPIO")
            or row.get("Municipio")
            or row.get("nome_municipio")
            or row.get("no_municipio")
            or ""
        ).strip()[:150]
        or None
    )

    valor_previsto = round(
        _parse_float(
            row.get("vl_estimativa")
            or row.get("Valor_Total_Previsto")
            or row.get("Saldo_Reprogramado_Exercicio_Anterior_Custeio")
        )
        or (
            _parse_float(row.get("prev_ed_infantil"))
            + _parse_float(row.get("prev_ens_fundamental"))
            + _parse_float(row.get("prev_ens_medio"))
        ),
        2,
    )
    valor_pago = round(
        _parse_float(
            row.get("Valor_Repasse")
            or row.get("vl_repasse")
            or row.get("vl_repasse_pago")
            or row.get("VL_PAGO_TOTAL")
            or row.get("Valor Total da Contratação")
            or row.get("Vl_total_escolas")
            or row.get("totalAmount")
            or row.get("totalTransferAmount")
        )
        or (
            _parse_float(row.get("vl_pagar_ed_infantil"))
            + _parse_float(row.get("vl_pagar_ens_fundamental"))
            + _parse_float(row.get("vl_pagar_ens_medio"))
        ),
        2,
    )
    valor_saldo = round(
        _parse_float(row.get("saldo_acumulado") or row.get("vl_diferenca")),
        2,
    )
    qtd_alunos = _parse_int(
        row.get("Quantidade_Alunos")
        or row.get("QT_ALUNOS")
        or row.get("qt_alunos")
        or row.get("qt_matricula_total")
        or row.get("qt_matricula_considerada"),
        default=-1,
    )
    qtd_escolas = _parse_int(
        row.get("Quantidade_Escolas") or row.get("QT_ESCOLA_UEX"),
        default=-1,
    )

    extras = _sanitizar_dict_lgpd(
        {
            k: v
            for k, v in row.items()
            if v not in (None, "")
            and k
            not in {
                "nu_ddd_entidade",
                "nu_telefone",
                "NO_NUTRICIONISTA",
                "NU_CRN",
            }
        }
    )

    ident_unico = (
        row.get("nu_seq_concessao")
        or row.get("NU_SOLICITACAO_ADESAO")
        or row.get("Co_recursos_repassados")
        or row.get("internalPlan")
        or row.get("DS_PROGRAMA_FNDE")
        or row.get("SG_DESTINACAO")
        or row.get("Modalidade_ensino")
        or row.get("DS_FUNCAO_NUTRICIONISTA")
        or row.get("conta")
        or row.get("tp_regime")
        or ""
    )
    chave_natural = calcular_sha256_bytes(
        f"{dataset_origem}|{exercicio}|{mes or 0}|{uf}|{cnpj or ''}|{co_entidade or ''}|{municipio or ''}|{ident_unico}|{no_entidade or ''}".encode()
    )
    payload = {
        "chave_natural": chave_natural,
        "programa": programa,
        "dataset_origem": dataset_origem,
        "produto_id": produto_id,
        "exercicio": exercicio,
        "mes": mes,
        "uf": uf,
        "esfera": esfera,
        "cnpj_entidade": cnpj,
        "co_entidade": co_entidade,
        "no_entidade": no_entidade,
        "municipio": municipio,
        "valor_previsto": valor_previsto,
        "valor_pago": valor_pago,
        "valor_saldo": valor_saldo,
        "qtd_alunos": qtd_alunos if qtd_alunos >= 0 else None,
        "qtd_escolas": qtd_escolas if qtd_escolas >= 0 else None,
        "dados_extras": extras,
    }
    payload["row_hash"] = calcular_sha256_bytes(
        json.dumps(payload, sort_keys=True).encode("utf-8")
    )
    return payload


def _excecoes_externas() -> tuple[type[BaseException], ...]:
    """Retorna excecoes de rede, S3/Silo e parsing esperadas em coletas externas."""
    tipos: list[type[BaseException]] = [
        OSError,
        ValueError,
        KeyError,
        RuntimeError,
        TimeoutError,
        LookupError,
        zipfile.BadZipFile,
    ]
    try:
        import httpx

        tipos.append(httpx.HTTPError)
    except ModuleNotFoundError:
        pass
    try:
        from botocore.exceptions import BotoCoreError, ClientError

        tipos.extend((ClientError, BotoCoreError))
    except ModuleNotFoundError:
        pass
    return tuple(tipos)


def _ler_manifesto_silo(storage: ProtocoloStorage, bucket: str, chave: str) -> dict[str, Any] | None:
    """Le manifesto de cache em Landing sem falhar quando o objeto ainda nao existe no S3/Silo."""
    verificar_existe = getattr(storage, "objeto_existe", None)
    if callable(verificar_existe) and not verificar_existe(bucket, chave):
        return None
    try:
        bruto = storage.ler_bytes(bucket, chave)
        dados = json.loads(bruto.decode("utf-8"))
        return dados if isinstance(dados, dict) else None
    except _excecoes_externas():
        return None


def _http_get_json(url: str, *, params: dict[str, Any] | None = None, timeout_s: float = 30.0) -> Any:
    try:
        import httpx

        resp = httpx.get(
            url,
            params=params,
            timeout=timeout_s,
            follow_redirects=True,
            headers={"User-Agent": "Mozilla/5.0"},
        )
        resp.raise_for_status()
        return resp.json()
    except ModuleNotFoundError:
        import urllib.parse
        import urllib.request

        alvo = f"{url}?{urllib.parse.urlencode(params)}" if params else url
        req = urllib.request.Request(alvo, headers={"User-Agent": "Mozilla/5.0", "Accept": "application/json"})
        with urllib.request.urlopen(req, timeout=timeout_s) as r:
            return json.loads(r.read().decode("utf-8"))


def _baixar_para_temporario(url: str, destino: Path, timeout_s: float) -> None:
    import shutil

    ultimo_erro: Exception | None = None
    for tentativa in range(1, 4):
        try:
            try:
                import httpx

                with (
                    httpx.stream(
                        "GET",
                        url,
                        timeout=timeout_s,
                        follow_redirects=True,
                        headers={"User-Agent": "Mozilla/5.0"},
                    ) as resp,
                    destino.open("wb") as out,
                ):
                    resp.raise_for_status()
                    for chunk in resp.iter_bytes(chunk_size=1024 * 1024):
                        out.write(chunk)
            except ModuleNotFoundError:
                import urllib.request

                req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
                with urllib.request.urlopen(req, timeout=timeout_s) as resp, destino.open("wb") as out:
                    shutil.copyfileobj(resp, out, length=1024 * 1024)
            return
        except _excecoes_externas() as exc:
            ultimo_erro = exc
            if tentativa < 3:
                time.sleep(2 * tentativa)
    if ultimo_erro is not None:
        raise ultimo_erro


def coletar_produto_antonieta_seduc(
    sessao: Session,
    storage: ProtocoloStorage,
    produto: ProdutoFndeConfig,
    *,
    config: ConfiguracaoDados | None = None,
    caminho_arquivo_local: Path | None = None,
    persistir_gold: bool = True,
    forcar_recoleta: bool = False,
) -> dict[str, Any]:
    """Coleta um produto FNDE Antonieta de Barros: bruto -> Landing, filtro MT/SEDUC-MT -> Bronze e Gold."""
    cfg = config or carregar_configuracao_dados()
    batch_id = f"fnde-{produto.produto_id}-{uuid4().hex[:8]}"
    inicio = time.monotonic()
    repo_aud = RepositorioPipelineAuditoria(sessao)

    try:
        meta_hash: str | None = None
        with tempfile.TemporaryDirectory() as tmpdir:
            if caminho_arquivo_local is not None:
                caminho_bruto = caminho_arquivo_local
                nome_bruto = caminho_arquivo_local.name
            else:
                meta_url = f"{BASE_ANTONIETA_API}/products/data-products/{produto.produto_id}/artifact-metadata"
                meta = _http_get_json(meta_url, timeout_s=float(cfg.pipeline_http_timeout_seconds))
                nome_bruto = str(meta.get("name") or f"produto_{produto.produto_id}.bin")
                assinatura_meta = f"{nome_bruto}|{meta.get('size')}|{meta.get('lastUpdated')}"
                meta_hash = calcular_sha256_bytes(assinatura_meta.encode("utf-8"))

                if not forcar_recoleta and not persistir_gold:
                    manifesto = _ler_manifesto_silo(
                        storage,
                        cfg.bucket_landing,
                        f"fnde/produtos/{produto.produto_id}/manifesto_{meta_hash}.json",
                    )
                    if manifesto is not None:
                        duracao_ms = int((time.monotonic() - inicio) * 1000)
                        repo_aud.registrar_execucao(
                            batch_id=batch_id,
                            pipeline_nome=f"fnde_{produto.nome_dataset}",
                            ferramenta="python",
                            etapa="landing_e_bronze",
                            status="concluida",
                            registros_lidos=0,
                            registros_gravados=0,
                            registros_duplicados_ignorados=1,
                            duracao_ms=duracao_ms,
                            detalhes={**manifesto, "cache_silo": True},
                        )
                        return {
                            "produto_id": produto.produto_id,
                            "dataset": produto.nome_dataset,
                            "programa": produto.programa,
                            "status": "cache_silo",
                            **manifesto,
                        }

                caminho_bruto = Path(tmpdir) / nome_bruto
                art_url = f"{BASE_ANTONIETA_API}/products/data-products/{produto.produto_id}/artifact"
                _baixar_para_temporario(
                    art_url,
                    caminho_bruto,
                    timeout_s=max(float(cfg.pipeline_http_timeout_seconds), 120.0),
                )

            sha_bruto = calcular_sha256_arquivo(caminho_bruto)
            res_landing = storage.enviar_se_ausente(
                cfg.bucket_landing,
                f"fnde/produtos/{produto.produto_id}/{sha_bruto}/{nome_bruto}",
                caminho_bruto.read_bytes(),
                sha256_esperado=sha_bruto,
            )

            linhas_filtradas: list[dict[str, str]] = []
            colunas: list[str] = []
            total_lido = 0
            for linha in _iterar_linhas_arquivo_comprimido(caminho_bruto):
                total_lido += 1
                if not colunas:
                    colunas = list(linha.keys())
                if produto.filtro_mt_seduc(linha):
                    linhas_filtradas.append(linha)

        buf = io.StringIO()
        if colunas:
            escritor = csv.DictWriter(buf, fieldnames=colunas, delimiter=";", lineterminator="\n")
            escritor.writeheader()
            escritor.writerows(linhas_filtradas)
        bytes_bronze = buf.getvalue().encode("utf-8")
        sha_bronze = calcular_sha256_bytes(bytes_bronze)
        res_bronze = storage.enviar_se_ausente(
            cfg.bucket_bronze,
            f"fnde/seduc_mt/{produto.grupo_destino}/{produto.nome_dataset}/{sha_bronze}/{produto.nome_dataset}.csv",
            bytes_bronze,
            sha256_esperado=sha_bronze,
            content_type="text/csv",
        )
        if meta_hash is not None:
            manifesto_bytes = json.dumps(
                {
                    "produto_id": produto.produto_id,
                    "landing_uri": res_landing.uri_s3,
                    "bronze_uri": res_bronze.uri_s3,
                    "seduc_mt": len(linhas_filtradas),
                },
                ensure_ascii=False,
            ).encode("utf-8")
            storage.enviar_se_ausente(
                cfg.bucket_landing,
                f"fnde/produtos/{produto.produto_id}/manifesto_{meta_hash}.json",
                manifesto_bytes,
                content_type="application/json",
            )

        gravados = 0
        ignorados = 0
        if persistir_gold and linhas_filtradas:
            repo_gold = RepositorioGold(sessao)
            if produto.grupo_destino == "fundeb":
                recs = [
                    normalizar_registro_fnde_fundeb(r, produto_id=produto.produto_id)
                    for r in linhas_filtradas
                ]
                gravados, ignorados = repo_gold.upsert_fnde_matriculas_fundeb(recs)
            elif produto.grupo_destino == "siope":
                recs = [
                    normalizar_registro_fnde_siope(
                        r, dataset_origem=produto.nome_dataset, produto_id=produto.produto_id
                    )
                    for r in linhas_filtradas
                ]
                gravados, ignorados = repo_gold.upsert_fnde_siope(recs)
            else:
                recs = [
                    normalizar_registro_fnde_repasse(
                        r,
                        programa=produto.programa,
                        dataset_origem=produto.nome_dataset,
                        produto_id=produto.produto_id,
                    )
                    for r in linhas_filtradas
                ]
                gravados, ignorados = repo_gold.upsert_fnde_repasses(recs)

        duracao_ms = int((time.monotonic() - inicio) * 1000)
        repo_aud.registrar_execucao(
            batch_id=batch_id,
            pipeline_nome=f"fnde_{produto.nome_dataset}",
            ferramenta="python",
            etapa="landing_bronze_gold",
            status="concluida",
            registros_lidos=total_lido,
            registros_gravados=gravados,
            registros_duplicados_ignorados=ignorados,
            duracao_ms=duracao_ms,
            detalhes={
                "produto_id": produto.produto_id,
                "linhas_seduc_mt": len(linhas_filtradas),
                "landing_uri": res_landing.uri_s3,
                "bronze_uri": res_bronze.uri_s3,
            },
        )
        return {
            "produto_id": produto.produto_id,
            "dataset": produto.nome_dataset,
            "programa": produto.programa,
            "lidos": total_lido,
            "seduc_mt": len(linhas_filtradas),
            "gravados": gravados,
            "ignorados": ignorados,
            "landing_uri": res_landing.uri_s3,
            "bronze_uri": res_bronze.uri_s3,
        }
    except _excecoes_externas() as exc:
        duracao_ms = int((time.monotonic() - inicio) * 1000)
        repo_aud.enviar_para_dlq(
            batch_id=batch_id,
            fonte=f"fnde_antonieta_{produto.produto_id}",
            caminho_bruto=f"{BASE_ANTONIETA_API}/products/data-products/{produto.produto_id}/artifact",
            etapa_falha="coleta_fnde",
            tipo_erro=type(exc).__name__,
            mensagem_erro=str(exc),
        )
        repo_aud.registrar_execucao(
            batch_id=batch_id,
            pipeline_nome=f"fnde_{produto.nome_dataset}",
            ferramenta="python",
            etapa="landing_bronze_gold",
            status="falha",
            registros_erro=1,
            duracao_ms=duracao_ms,
            erro=str(exc),
        )
        return {
            "produto_id": produto.produto_id,
            "dataset": produto.nome_dataset,
            "erro": f"{type(exc).__name__}: {exc}",
        }


def coletar_transfers_fnde_seduc(
    sessao: Session,
    storage: ProtocoloStorage,
    *,
    anos: tuple[int, ...] = (2022, 2023, 2024, 2025, 2026),
    config: ConfiguracaoDados | None = None,
    persistir_gold: bool = True,
) -> dict[str, Any]:
    """Coleta APIs REST /transfers (por plano interno e CNPJ SEDUC-MT) e OData PNAE estadual."""
    cfg = config or carregar_configuracao_dados()
    batch_id = f"fnde-api-{uuid4().hex[:8]}"
    inicio = time.monotonic()
    repo_aud = RepositorioPipelineAuditoria(sessao)
    registros_gold: list[dict[str, Any]] = []
    erros = 0

    for programa in ("pnae", "pnate"):
        for ano in anos:
            url = f"{BASE_ANTONIETA_API}/transfers/{programa}/grouped-by/internal-plan"
            try:
                resposta = _http_get_json(
                    url,
                    params={"fiscal_year": ano, "uf": "MT", "cnpj": CNPJ_SEDUC_MT},
                    timeout_s=float(cfg.pipeline_http_timeout_seconds),
                )
                payload = json.dumps(resposta, ensure_ascii=False).encode("utf-8")
                sha = calcular_sha256_bytes(payload)
                storage.enviar_se_ausente(
                    cfg.bucket_bronze,
                    f"fnde/seduc_mt/repasses/{programa}_transfers_{ano}/{sha}/{programa}_{ano}.json",
                    payload,
                    sha256_esperado=sha,
                    content_type="application/json",
                )
                if not isinstance(resposta, dict):
                    continue
                if _limpar_cnpj(resposta.get("cnpj")) != CNPJ_SEDUC_MT:
                    continue
                planos = resposta.get("transfers") or []
                for plano in planos:
                    if not isinstance(plano, dict):
                        continue
                    item_enriq = {
                        "fiscalYear": resposta.get("fiscalYear") or ano,
                        "uf": resposta.get("uf") or "MT",
                        "municipio": resposta.get("municipality") or "CUIABA",
                        "cnpj": CNPJ_SEDUC_MT,
                        "no_razao_social": resposta.get("legalName")
                        or "SECRETARIA DE ESTADO DE EDUCACAO DE MATO GROSSO",
                        "esfera": resposta.get("administrativeLevel") or "ESTADUAL",
                        "internalPlan": plano.get("internalPlan") or f"{programa.upper()}_GERAL",
                        "totalAmount": plano.get("totalAmount") or 0,
                        "parcelas": plano.get("transfers") or [],
                    }
                    registros_gold.append(
                        normalizar_registro_fnde_repasse(
                            item_enriq,
                            programa=programa.upper(),
                            dataset_origem=f"{programa}_transfers_api",
                        )
                    )
            except _excecoes_externas() as exc:
                if "404" in str(exc):
                    continue
                erros += 1
                repo_aud.enviar_para_dlq(
                    batch_id=batch_id,
                    fonte=f"fnde_transfers_{programa}",
                    caminho_bruto=f"{url}?fiscal_year={ano}&uf=MT&cnpj={CNPJ_SEDUC_MT}",
                    etapa_falha="coleta_api_transfers",
                    tipo_erro=type(exc).__name__,
                    mensagem_erro=str(exc),
                )

    try:
        filtro_odata = quote("Estado eq 'MT' and Esfera_governo eq 'ESTADUAL'", safe="")
        dados_od: list[dict[str, Any]] = []
        skip = 0
        tamanho_pagina = 500
        while skip < 50000:
            url_odata = (
                f"{URL_PNAE_ODATA}?$filter={filtro_odata}"
                f"&$orderby=Co_recursos_repassados&$top={tamanho_pagina}&$skip={skip}&$format=json"
            )
            lote = _http_get_json(
                url_odata, timeout_s=float(cfg.pipeline_http_timeout_seconds)
            ).get("value", [])
            if not lote:
                break
            dados_od.extend(lote)
            if len(lote) < tamanho_pagina:
                break
            skip += tamanho_pagina

        payload_od = json.dumps(dados_od, ensure_ascii=False).encode("utf-8")
        sha_od = calcular_sha256_bytes(payload_od)
        storage.enviar_se_ausente(
            cfg.bucket_bronze,
            f"fnde/seduc_mt/repasses/pnae_odata_estadual/{sha_od}/pnae_odata.json",
            payload_od,
            sha256_esperado=sha_od,
            content_type="application/json",
        )
        for row in dados_od:
            registros_gold.append(
                normalizar_registro_fnde_repasse(
                    row,
                    programa="PNAE",
                    dataset_origem="pnae_odata_estadual",
                )
            )
    except _excecoes_externas() as exc:
        erros += 1
        repo_aud.enviar_para_dlq(
            batch_id=batch_id,
            fonte="fnde_pnae_odata",
            caminho_bruto=URL_PNAE_ODATA,
            etapa_falha="coleta_odata_pnae",
            tipo_erro=type(exc).__name__,
            mensagem_erro=str(exc),
        )

    gravados = 0
    ignorados = 0
    if persistir_gold and registros_gold:
        gravados, ignorados = RepositorioGold(sessao).upsert_fnde_repasses(registros_gold)

    duracao_ms = int((time.monotonic() - inicio) * 1000)
    repo_aud.registrar_execucao(
        batch_id=batch_id,
        pipeline_nome="fnde_apis_rest_odata",
        ferramenta="python",
        etapa="bronze_e_gold",
        status="concluida" if erros == 0 else "concluida_com_dlq",
        registros_lidos=len(registros_gold),
        registros_gravados=gravados,
        registros_duplicados_ignorados=ignorados,
        registros_erro=erros,
        duracao_ms=duracao_ms,
    )
    return {
        "batch_id": batch_id,
        "lidos": len(registros_gold),
        "gravados": gravados,
        "ignorados": ignorados,
        "erros": erros,
    }


def coletar_fnde_seduc_mt(
    sessao: Session,
    storage: ProtocoloStorage,
    *,
    grupos: tuple[str, ...] | None = None,
    incluir_apis: bool = True,
    apenas_prioritarios: bool = True,
    persistir_gold: bool = True,
    forcar_recoleta: bool = False,
    config: ConfiguracaoDados | None = None,
) -> dict[str, Any]:
    """Executa a coleta completa de todos os paineis/bases FNDE para Mato Grosso (SEDUC-MT)."""
    cfg = config or carregar_configuracao_dados()
    alvos = [
        p
        for p in PRODUTOS_FNDE_SEDUC_MT
        if (p.padrao_prioritario or not apenas_prioritarios)
        and (grupos is None or p.grupo_destino in grupos)
    ]
    resultados = [
        coletar_produto_antonieta_seduc(
            sessao,
            storage,
            produto,
            config=cfg,
            persistir_gold=persistir_gold,
            forcar_recoleta=forcar_recoleta,
        )
        for produto in alvos
    ]
    apis: dict[str, Any] | None = None
    if incluir_apis:
        apis = coletar_transfers_fnde_seduc(
            sessao,
            storage,
            config=cfg,
            persistir_gold=persistir_gold,
        )
    return {
        "grupos": list(grupos) if grupos is not None else ["todos"],
        "produtos": resultados,
        "apis": apis,
        "total_produtos": len(resultados),
        "total_erros_produtos": sum(1 for r in resultados if "erro" in r),
    }
