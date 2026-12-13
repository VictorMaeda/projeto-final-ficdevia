import pytest

from engenharia_dados.recuperacao.politica_elegibilidade import (
    DecisaoElegibilidade,
    MotivoElegibilidade,
    SnapshotElegibilidade,
    avaliar_elegibilidade,
)

HASH = "a" * 64


def _snapshot(**kwargs) -> SnapshotElegibilidade:
    valores = {
        "autorizado": True,
        "vigente": True,
        "nao_confiavel": False,
        "estado_geracao": "concluida",
        "tecnicamente_indexavel": True,
        "versao_documento_id": 1,
        "geracao_id": 2,
        "generation_id": HASH,
        "chunk_id": "b" * 64,
        "chunk_fingerprint": "c" * 64,
        "chunk_geracao_id": 2,
        "chunk_versao_documento_id": 1,
        "chunk_generation_id": HASH,
    }
    valores.update(kwargs)
    return SnapshotElegibilidade(**valores)


def test_snapshot_completo_elegivel():
    decisao = avaliar_elegibilidade(_snapshot())
    assert decisao.elegivel
    assert decisao.motivo is MotivoElegibilidade.ELEGIVEL


@pytest.mark.parametrize(
    ("campo", "valor", "motivo"),
    [
        ("autorizado", False, MotivoElegibilidade.NAO_AUTORIZADA),
        ("vigente", False, MotivoElegibilidade.VERSAO_NAO_VIGENTE),
        ("nao_confiavel", True, MotivoElegibilidade.FONTE_NAO_CONFIAVEL),
        ("tecnicamente_indexavel", False, MotivoElegibilidade.CHUNK_NAO_INDEXAVEL),
        ("versao_documento_id", None, MotivoElegibilidade.PROVENIENCIA_INCONSISTENTE),
        ("chunk_id", None, MotivoElegibilidade.PROVENIENCIA_INCONSISTENTE),
    ],
)
def test_rejeita_dimensao_invalida(campo, valor, motivo):
    decisao = avaliar_elegibilidade(_snapshot(**{campo: valor}))
    assert not decisao.elegivel
    assert decisao.motivo is motivo


@pytest.mark.parametrize("estado", ["pendente", "processando", "falha", "cancelada", None])
def test_somente_geracao_concluida_e_elegivel(estado):
    decisao = avaliar_elegibilidade(_snapshot(estado_geracao=estado))
    assert decisao.motivo is MotivoElegibilidade.GERACAO_NAO_CONCLUIDA


def test_ausencia_de_autorizacao_nao_e_convertida_em_permissao():
    decisao = avaliar_elegibilidade(_snapshot(autorizado=None))
    assert decisao.motivo is MotivoElegibilidade.NAO_AUTORIZADA


def test_snapshot_e_decisao_sao_imutaveis():
    snapshot = _snapshot()
    with pytest.raises(AttributeError):
        snapshot.autorizado = False
    decisao = avaliar_elegibilidade(snapshot)
    with pytest.raises(AttributeError):
        decisao.elegivel = False


@pytest.mark.parametrize(
    ("elegivel", "motivo"),
    [(True, MotivoElegibilidade.NAO_AUTORIZADA), (False, MotivoElegibilidade.ELEGIVEL)],
)
def test_decisao_nao_permite_combinacao_impossivel(elegivel, motivo):
    with pytest.raises(ValueError):
        DecisaoElegibilidade(elegivel, motivo)


@pytest.mark.parametrize(
    "campo",
    ["chunk_geracao_id", "chunk_versao_documento_id", "chunk_generation_id"],
)
def test_rejeita_proveniencia_preenchida_mas_divergente(campo):
    valor = 999 if campo != "chunk_generation_id" else "d" * 64
    decisao = avaliar_elegibilidade(_snapshot(**{campo: valor}))
    assert decisao.motivo is MotivoElegibilidade.PROVENIENCIA_INCONSISTENTE
