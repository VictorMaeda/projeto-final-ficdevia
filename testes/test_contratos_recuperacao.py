import math

import pytest

from engenharia_dados.recuperacao.contratos_recuperacao import (
    CandidataRevisao,
    CitacaoRecuperada,
    EntradaRecuperacao,
    EstadoRecuperacao,
    EvidenciaRecuperada,
    MotivoRevisao,
    ResultadoRecuperacao,
)

HASH = "a" * 64


def _citacao() -> CitacaoRecuperada:
    return CitacaoRecuperada(1, HASH, 2, HASH, 0, {"pagina": 3})


def _evidencia(**kwargs) -> EvidenciaRecuperada:
    valores = {
        "versao_documento_id": 1,
        "chunk_id": HASH,
        "chunk_fingerprint": "b" * 64,
        "generation_id": "c" * 64,
        "conteudo": "trecho oficial",
        "ordem": 0,
        "citacoes": (_citacao(),),
        "codigo_documento": "SED01",
        "titulo_fonte": "Fonte",
        "sha256_documento": "d" * 64,
        "metadados": {"origem": {"pagina": 3}},
        "fonte_autorizada": True,
        "fonte_vigente": True,
        "fonte_confiavel": True,
    }
    valores.update(kwargs)
    return EvidenciaRecuperada(**valores)


def test_entrada_valida_e_limite_controlado():
    entrada = EntradaRecuperacao("matricula", servico="SED01", fontes=("F1",))
    assert entrada.limite == 10


@pytest.mark.parametrize("limite", [0, 101, True, 1.5])
def test_entrada_rejeita_limite_invalido(limite):
    with pytest.raises((TypeError, ValueError)):
        EntradaRecuperacao("consulta", limite=limite)


def test_entrada_rejeita_filtros_duplicados():
    with pytest.raises(ValueError):
        EntradaRecuperacao("consulta", fontes=("F1", "F1"))
    with pytest.raises(ValueError):
        EntradaRecuperacao("consulta", versoes_documento=(1, 1))


@pytest.mark.parametrize("servicos", [("",), ("SED01", "SED01"), ["SED01"]])
def test_evidencia_rejeita_servicos_relacionados_invalidos(servicos):
    with pytest.raises((TypeError, ValueError)):
        _evidencia(servicos_relacionados=servicos)


def test_citacao_e_evidencia_preservam_proveniencia_e_copia_json():
    localizacao = {"pagina": {"numero": 3}}
    citacao = CitacaoRecuperada(1, HASH, 2, HASH, 0, localizacao)
    evidencia = _evidencia(metadados={"origem": {"pagina": 3}})
    localizacao["pagina"]["numero"] = 99
    assert citacao.localizacao == {"pagina": {"numero": 3}}
    assert evidencia.citacoes[0].localizacao == {"pagina": 3}


def test_resultado_de_evidencia_exige_proveniencia_confiavel():
    resultado = ResultadoRecuperacao(EstadoRecuperacao.EVIDENCIA, (_evidencia(),), (_citacao(),))
    assert resultado.estado is EstadoRecuperacao.EVIDENCIA
    with pytest.raises(ValueError):
        _evidencia(fonte_confiavel=False)


def test_revisao_preserva_aceitas_e_candidatas_separadas():
    candidata = CandidataRevisao(1, HASH, "c" * 64, "texto", (_citacao(),), MotivoRevisao.VIGENCIA_INDETERMINADA)
    resultado = ResultadoRecuperacao(
        EstadoRecuperacao.REVISAO_NECESSARIA,
        evidencias=(_evidencia(),), citacoes=(_citacao(),),
        revisao_necessaria=True, motivo="vigência indeterminada",
        candidatas_revisao=(candidata,),
    )
    assert resultado.evidencias == (_evidencia(),)
    assert resultado.candidatas_revisao == (candidata,)
    with pytest.raises(ValueError):
        ResultadoRecuperacao(EstadoRecuperacao.EVIDENCIA, (_evidencia(),), (_citacao(),), candidatas_revisao=(candidata,))
    with pytest.raises(ValueError):
        CandidataRevisao(1, HASH, "c" * 64, "texto", (), MotivoRevisao.VIGENCIA_INDETERMINADA)


def test_ausencia_e_conflito_exigem_estados_explicitos():
    vazio = ResultadoRecuperacao(EstadoRecuperacao.AUSENCIA, revisao_necessaria=True, motivo="sem evidencia")
    assert vazio.evidencias == ()
    conflito = ResultadoRecuperacao(
        EstadoRecuperacao.CONFLITO, revisao_necessaria=True, motivo="fontes divergentes"
    )
    assert conflito.revisao_necessaria
    with pytest.raises(ValueError):
        ResultadoRecuperacao(EstadoRecuperacao.CONFLITO)
    with pytest.raises(ValueError):
        ResultadoRecuperacao(EstadoRecuperacao.AUSENCIA, motivo="sem evidencia")


def test_estados_nao_utilizaveis_nao_expoem_evidencias_aceitas():
    with pytest.raises(ValueError):
        ResultadoRecuperacao(
            EstadoRecuperacao.NAO_CONFIAVEL,
            evidencias=(_evidencia(),),
            revisao_necessaria=True,
            motivo="fonte nao confiavel",
        )


def test_citacoes_do_resultado_devem_corresponder_as_evidencias():
    with pytest.raises(ValueError):
        ResultadoRecuperacao(EstadoRecuperacao.EVIDENCIA, (_evidencia(),), ())


def test_resultado_rejeita_evidencia_nao_confiavel_como_aceita():
    with pytest.raises(ValueError):
        EvidenciaRecuperada(
            versao_documento_id=1,
            chunk_id=HASH,
            chunk_fingerprint=HASH,
            generation_id=HASH,
            conteudo="x",
            ordem=0,
            fonte_autorizada=False,
            fonte_vigente=True,
            fonte_confiavel=True,
        )


def test_json_rejeita_tipos_ciclos_e_numeros_nao_finitos():
    ciclo = {}
    ciclo["self"] = ciclo
    with pytest.raises(ValueError):
        _evidencia(metadados=ciclo)
    with pytest.raises(ValueError):
        _evidencia(metadados={"valor": math.inf})
    with pytest.raises(TypeError):
        _evidencia(metadados={"valor": object()})


def test_tipos_json_booleano_e_inteiro_sao_preservados():
    evidencia = _evidencia(metadados={"ativo": True, "quantidade": 1, "nulo": None})
    assert evidencia.metadados == {"ativo": True, "quantidade": 1, "nulo": None}
    assert type(evidencia.metadados["ativo"]) is bool


def test_tuplas_aninhadas_sao_normalizadas_para_arrays_json():
    evidencia = _evidencia(metadados={"itens": (1, 2)})
    assert evidencia.metadados["itens"] == [1, 2]


def test_json_aninhado_permanece_imutavel_em_citacao_evidencia_e_resultado():
    citacao = _citacao()
    evidencia = _evidencia(metadados={"origem": {"paginas": [1, 2]}})
    resultado = ResultadoRecuperacao(
        EstadoRecuperacao.AUSENCIA,
        revisao_necessaria=True,
        motivo="sem evidencia",
        detalhes={"fontes": {"ids": [1, 2]}},
    )
    for valor, chave in (
        (citacao.localizacao, "pagina"),
        (evidencia.metadados["origem"], "paginas"),
        (resultado.detalhes["fontes"], "ids"),
    ):
        with pytest.raises(TypeError):
            valor[chave] = []
    with pytest.raises(TypeError):
        evidencia.metadados["origem"]["paginas"].append(3)
    with pytest.raises(TypeError):
        resultado.detalhes["fontes"]["ids"].append(3)


def test_json_externo_nao_altera_valor_congelado():
    detalhes = {"origem": {"ids": [1]}}
    resultado = ResultadoRecuperacao(
        EstadoRecuperacao.AUSENCIA, revisao_necessaria=True, motivo="sem evidencia", detalhes=detalhes
    )
    detalhes["origem"]["ids"].append(2)
    assert resultado.detalhes == {"origem": {"ids": [1]}}
