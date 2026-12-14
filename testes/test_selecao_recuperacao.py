from dataclasses import replace

import pytest

from engenharia_dados.recuperacao.adaptador_evidencia import (
    SnapshotEvidenciaRecuperacao,
    adaptar_snapshot_evidencia,
)
from engenharia_dados.recuperacao.contratos_recuperacao import (
    CitacaoRecuperada,
    EntradaRecuperacao,
    EstadoRecuperacao,
)
from engenharia_dados.recuperacao.politica_elegibilidade import SnapshotElegibilidade
from engenharia_dados.recuperacao.selecao import selecionar_evidencias

HASH = "a" * 64


@pytest.mark.parametrize(
    ("servicos", "estado"),
    [
        (("SED01",), EstadoRecuperacao.EVIDENCIA),
        (("OUTRO",), EstadoRecuperacao.AUSENCIA),
        ((), EstadoRecuperacao.AUSENCIA),
        (None, EstadoRecuperacao.NAO_CONFIAVEL),
    ],
)
def test_selecao_distingue_servicos_conhecidos_e_indisponiveis(servicos, estado):
    evidencia = replace(_evidencia(), servicos_relacionados=servicos)
    resultado = selecionar_evidencias(EntradaRecuperacao("q", servico="SED01"), (evidencia,))
    assert evidencia.servicos_relacionados == servicos
    assert resultado.estado is estado
    if servicos is None:
        assert resultado.revisao_necessaria


def _evidencia(**kwargs):
    elegibilidade = SnapshotElegibilidade(
        autorizado=True, vigente=True, nao_confiavel=False, estado_geracao="concluida",
        tecnicamente_indexavel=True, versao_documento_id=1, geracao_id=2,
        generation_id=HASH, chunk_id=kwargs.pop("chunk_id", "b" * 64),
        chunk_fingerprint=kwargs.pop("chunk_fingerprint", "c" * 64),
        chunk_geracao_id=2, chunk_versao_documento_id=1, chunk_generation_id=HASH,
    )
    return adaptar_snapshot_evidencia(SnapshotEvidenciaRecuperacao(
        elegibilidade=elegibilidade, conteudo=kwargs.pop("conteudo", "texto"),
        ordem=kwargs.pop("ordem", 0), citacoes=kwargs.pop("citacoes", ()),
        codigo_documento=kwargs.pop("codigo_documento", "SED01"), metadados=kwargs.pop("metadados", {}),
        **kwargs,
    ))


def test_seleciona_preserva_ordem_filtra_versao_e_limita():
    candidatos = (_evidencia(ordem=1), _evidencia(chunk_id="d" * 64, ordem=2))
    resultado = selecionar_evidencias(EntradaRecuperacao("q", limite=1), candidatos)
    assert resultado.estado is EstadoRecuperacao.EVIDENCIA
    assert [item.ordem for item in resultado.evidencias] == [1]


def test_filtro_por_fonte_e_versao():
    resultado = selecionar_evidencias(
        EntradaRecuperacao("q", fontes=("OUTRA",)), (_evidencia(),)
    )
    assert resultado.estado is EstadoRecuperacao.AUSENCIA


def test_servico_nao_e_ignorado_silenciosamente():
    resultado = selecionar_evidencias(
        EntradaRecuperacao("q", servico="SED01"), (_evidencia(),)
    )
    assert resultado.estado is EstadoRecuperacao.AUSENCIA


def test_filtro_por_servico_usa_somente_servicos_declarados():
    candidato = _evidencia(servicos_relacionados=("SED01", "CENSO"))
    resultado = selecionar_evidencias(EntradaRecuperacao("q", servico="SED01"), (candidato,))
    assert resultado.estado is EstadoRecuperacao.EVIDENCIA
    assert resultado.evidencias == (candidato,)


def test_servicos_indisponiveis_preservam_aceita_independente():
    aceita = _evidencia(servicos_relacionados=("SED01",))
    citacao = CitacaoRecuperada(1, "e" * 64, 3, "f" * 64, 0)
    pendente = replace(
        _evidencia(chunk_id="e" * 64, citacoes=(citacao,)),
        servicos_relacionados=None,
    )
    resultado = selecionar_evidencias(EntradaRecuperacao("q", servico="SED01"), (aceita, pendente))
    assert resultado.estado is EstadoRecuperacao.REVISAO_NECESSARIA
    assert resultado.evidencias == (aceita,)
    assert len(resultado.candidatas_revisao) == 1
    assert resultado.candidatas_revisao[0].citacoes == (citacao,)
    assert pendente not in resultado.evidencias


def test_filtro_por_servico_combinado_com_fonte_e_versao():
    candidato = _evidencia(codigo_documento="SED01", servicos_relacionados=("CENSO",))
    resultado = selecionar_evidencias(
        EntradaRecuperacao("q", servico="CENSO", fontes=("SED01",), versoes_documento=(1,)),
        (candidato,),
    )
    assert resultado.estado is EstadoRecuperacao.EVIDENCIA


def test_politicas_de_vigencia_e_confiabilidade_nao_sao_ignoradas():
    with pytest.raises(ValueError):
        selecionar_evidencias(EntradaRecuperacao("q", exigir_vigente=False), (_evidencia(),))
    with pytest.raises(ValueError):
        selecionar_evidencias(EntradaRecuperacao("q", excluir_nao_confiavel=False), (_evidencia(),))


def test_vazio_exige_revisao():
    resultado = selecionar_evidencias(EntradaRecuperacao("q"), ())
    assert resultado.estado is EstadoRecuperacao.AUSENCIA
    assert resultado.revisao_necessaria


def test_deduplica_evidencias_identicas_sem_perder_ordem():
    evidencia = _evidencia()
    resultado = selecionar_evidencias(EntradaRecuperacao("q"), (evidencia, evidencia))
    assert len(resultado.evidencias) == 1


def test_relevancia_diferente_nao_e_conflito_documental():
    primeira = _evidencia(relevancia=0.9)
    segunda = _evidencia(relevancia=0.1)
    resultado = selecionar_evidencias(EntradaRecuperacao("q"), (primeira, segunda))
    assert resultado.estado is EstadoRecuperacao.EVIDENCIA
    assert resultado.evidencias == (primeira,)


def test_conflito_do_mesmo_chunk_exige_revisao():
    resultado = selecionar_evidencias(
        EntradaRecuperacao("q"), (_evidencia(), _evidencia(conteudo="outro"))
    )
    assert resultado.estado is EstadoRecuperacao.CONFLITO
    assert resultado.revisao_necessaria


def test_citacoes_agregadas_seguem_a_ordem():
    c1 = CitacaoRecuperada(1, "b" * 64, 2, "d" * 64, 0)
    c2 = CitacaoRecuperada(1, "e" * 64, 3, "f" * 64, 1)
    resultado = selecionar_evidencias(
        EntradaRecuperacao("q"),
        (_evidencia(citacoes=(c1,)), _evidencia(chunk_id="e" * 64, citacoes=(c2,))),
    )
    assert resultado.citacoes == (c1, c2)


def test_nao_muta_candidatos():
    evidencia = _evidencia(metadados={"a": {"b": 1}})
    selecionar_evidencias(EntradaRecuperacao("q"), (evidencia,))
    assert evidencia.metadados == {"a": {"b": 1}}
