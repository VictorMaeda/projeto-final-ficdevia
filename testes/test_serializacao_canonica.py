import hashlib
import math

import pytest

from engenharia_dados.identidade.serializacao_canonica import (
    CANONICAL_SERIALIZATION_VERSION,
    canonical_json_bytes,
    sha256_bytes,
    sha256_canonical,
)


def test_contrato_e_determinismo_de_objetos() -> None:
    assert CANONICAL_SERIALIZATION_VERSION == "canonical-json-v1"
    primeiro = {"b": 2, "a": ["á", True, None]}
    segundo = {"a": ["á", True, None], "b": 2}
    assert canonical_json_bytes(primeiro) == canonical_json_bytes(segundo)
    assert sha256_canonical(primeiro) == sha256_canonical(segundo)


def test_ordem_de_lista_faz_parte_da_serializacao() -> None:
    assert canonical_json_bytes([1, 2]) != canonical_json_bytes([2, 1])


def test_tipos_json_aceitos_e_unicode() -> None:
    valor = {"texto": "ação 中文", "inteiro": 7, "float": 1.5, "bool": False, "nulo": None}
    assert canonical_json_bytes(valor) == (
        b'{"bool":false,"float":1.5,"inteiro":7,"nulo":null,"texto":"a\xc3\xa7\xc3\xa3o '
        b'\xe4\xb8\xad\xe6\x96\x87"}'
    )
    assert canonical_json_bytes((1, {"aninhado": [True, None]})) == b'[1,{"aninhado":[true,null]}]'


def test_none_false_zero_e_string_vazia_sao_distintos() -> None:
    valores = [None, False, 0, ""]
    assert len({canonical_json_bytes(valor) for valor in valores}) == 4
    assert len({sha256_canonical(valor) for valor in valores}) == 4


@pytest.mark.parametrize("valor", [{1: "chave"}, {"valor": object()}, {"valor": {1, 2}}])
def test_rejeita_tipos_nao_suportados(valor) -> None:
    with pytest.raises(TypeError):
        canonical_json_bytes(valor)


@pytest.mark.parametrize("valor", [math.nan, math.inf, -math.inf])
def test_rejeita_floats_nao_finitos(valor: float) -> None:
    with pytest.raises(ValueError):
        canonical_json_bytes(valor)


def test_rejeita_estrutura_ciclica() -> None:
    valor: list[object] = []
    valor.append(valor)
    with pytest.raises(ValueError):
        canonical_json_bytes(valor)


def test_hash_de_bytes_e_sha256_padrao() -> None:
    conteudo = b"SEDUC-MT"
    esperado = hashlib.sha256(conteudo).hexdigest()
    assert sha256_bytes(conteudo) == esperado
    assert len(esperado) == 64
    assert esperado == esperado.lower()


def test_alteracoes_de_conteudo_alteram_hash() -> None:
    assert sha256_canonical({"valor": "antes"}) != sha256_canonical({"valor": "depois"})
    assert sha256_canonical({"valor": 1}) != sha256_canonical({"valor": 2})


def test_hash_de_bytes_exige_bytes() -> None:
    with pytest.raises(TypeError):
        sha256_bytes("texto")
