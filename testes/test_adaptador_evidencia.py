import pytest

from engenharia_dados.recuperacao.adaptador_evidencia import (
    CandidatoInelegivel,
    SnapshotEvidenciaRecuperacao,
    adaptar_snapshot_evidencia,
)
from engenharia_dados.recuperacao.contratos_recuperacao import CitacaoRecuperada
from engenharia_dados.recuperacao.politica_elegibilidade import (
    MotivoElegibilidade,
    SnapshotElegibilidade,
)

HASH = "a" * 64


def _elegibilidade(**kwargs) -> SnapshotElegibilidade:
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


def _snapshot(**kwargs) -> SnapshotEvidenciaRecuperacao:
    valores = {
        "elegibilidade": _elegibilidade(),
        "conteudo": "Título — informação oficial",
        "ordem": 4,
        "citacoes": (CitacaoRecuperada(1, "b" * 64, 3, "d" * 64, 0),),
        "codigo_documento": "SED01",
        "titulo_fonte": "Fonte oficial",
        "sha256_documento": "e" * 64,
        "secao": "Matrícula",
        "metadados": {"origem": {"pagina": 2}},
        "relevancia": 0.9,
        "servicos_relacionados": ("matricula", "censo"),
    }
    valores.update(kwargs)
    return SnapshotEvidenciaRecuperacao(**valores)


def test_adapta_snapshot_elegivel_preservando_campos():
    evidencia = adaptar_snapshot_evidencia(_snapshot())
    assert evidencia.conteudo == "Título — informação oficial"
    assert evidencia.ordem == 4
    assert evidencia.chunk_id == "b" * 64
    assert evidencia.chunk_fingerprint == "c" * 64
    assert evidencia.generation_id == HASH
    assert evidencia.citacoes[0].elemento_id == 3
    assert evidencia.metadados == {"origem": {"pagina": 2}}
    assert evidencia.servicos_relacionados == ("matricula", "censo")


def test_adaptador_copia_metadados_e_preserva_none():
    metadados = {"a": {"b": 1}}
    evidencia = adaptar_snapshot_evidencia(_snapshot(metadados=metadados, sha256_documento=None))
    metadados["a"]["b"] = 9
    assert evidencia.metadados == {"a": {"b": 1}}
    assert evidencia.sha256_documento is None


def test_adaptador_copia_servicos_relacionados():
    servicos = ["matricula", "censo"]
    with pytest.raises(TypeError):
        adaptar_snapshot_evidencia(_snapshot(servicos_relacionados=servicos))
    evidencia = adaptar_snapshot_evidencia(_snapshot(servicos_relacionados=tuple(servicos)))
    assert evidencia.servicos_relacionados == tuple(servicos)


@pytest.mark.parametrize(
    "campo",
    ["autorizado", "vigente", "nao_confiavel", "estado_geracao", "tecnicamente_indexavel"],
)
def test_rejeita_candidato_inelegivel_preservando_motivo(campo):
    valor = {"autorizado": False, "vigente": False, "nao_confiavel": True,
             "estado_geracao": "processando", "tecnicamente_indexavel": False}[campo]
    with pytest.raises(CandidatoInelegivel) as exc_info:
        adaptar_snapshot_evidencia(_snapshot(elegibilidade=_elegibilidade(**{campo: valor})))
    assert exc_info.value.decisao.motivo is not MotivoElegibilidade.ELEGIVEL


def test_rejeita_proveniencia_divergente_sem_produzir_evidencia():
    with pytest.raises(CandidatoInelegivel) as exc_info:
        adaptar_snapshot_evidencia(
            _snapshot(elegibilidade=_elegibilidade(chunk_geracao_id=99))
        )
    assert exc_info.value.decisao.motivo is MotivoElegibilidade.PROVENIENCIA_INCONSISTENTE


@pytest.mark.parametrize(
    "citacao",
    [
        CitacaoRecuperada(9, "b" * 64, 3, "d" * 64, 0),
        CitacaoRecuperada(1, HASH, 3, "d" * 64, 0),
    ],
)
def test_rejeita_citacao_de_outra_versao_ou_chunk(citacao):
    with pytest.raises(CandidatoInelegivel) as exc_info:
        adaptar_snapshot_evidencia(_snapshot(citacoes=(citacao,)))
    assert exc_info.value.decisao.motivo is MotivoElegibilidade.PROVENIENCIA_INCONSISTENTE


def test_nao_acessa_sessao_ou_orm():
    evidencia = adaptar_snapshot_evidencia(_snapshot())
    assert not hasattr(evidencia, "sessao")
