from __future__ import annotations

from dataclasses import FrozenInstanceError

import pytest

from engenharia_dados.banco.contratos_repositorio_chunking import (
    EntradaPersistenciaChunking,
    PosseChunking,
    RepositorioPersistenciaChunking,
    ResultadoPersistenciaChunking,
)


def test_posse_chunking_e_entrada_sao_imutaveis() -> None:
    posse = PosseChunking(
        geracao_id=1, generation_id="a" * 64, worker_id="worker-a", fencing_token=2, numero_tentativa=1
    )
    with pytest.raises(FrozenInstanceError):
        posse.worker_id = "worker-b"  # type: ignore[misc]


@pytest.mark.parametrize(
    ("campo", "valor"),
    [
        ("geracao_id", 0),
        ("fencing_token", 0),
        ("numero_tentativa", 0),
        ("worker_id", ""),
    ],
)
def test_posse_rejeita_identificadores_invalidos(campo: str, valor: object) -> None:
    valores: dict[str, object] = {
        "geracao_id": 1,
        "generation_id": "a" * 64,
        "worker_id": "worker-a",
        "fencing_token": 1,
        "numero_tentativa": 1,
    }
    valores[campo] = valor
    with pytest.raises(ValueError):
        PosseChunking(**valores)  # type: ignore[arg-type]


def test_resultado_rejeita_contagens_negativas() -> None:
    with pytest.raises(ValueError, match="spans_persistidos"):
        ResultadoPersistenciaChunking(
            geracao_id=1,
            generation_id="a" * 64,
            versao_documento_id=1,
            chunks_persistidos=0,
            spans_persistidos=-1,
            worker_id="worker-a",
            fencing_token=1,
            numero_tentativa=1,
            estado_final="concluida",
        )


def test_resultado_valida_identidade_e_expoe_rastreabilidade_operacional() -> None:
    resultado = ResultadoPersistenciaChunking(
        geracao_id=1,
        generation_id="a" * 64,
        versao_documento_id=2,
        chunks_persistidos=3,
        spans_persistidos=4,
        worker_id="worker-a",
        fencing_token=5,
        numero_tentativa=2,
        estado_final="concluida",
    )

    assert resultado.worker_id == "worker-a"
    assert resultado.fencing_token == 5
    assert resultado.numero_tentativa == 2
    assert resultado.estado_final == "concluida"

    with pytest.raises(ValueError, match="generation_id"):
        ResultadoPersistenciaChunking(
            geracao_id=1,
            generation_id="identidade-invalida",
            versao_documento_id=2,
            chunks_persistidos=0,
            spans_persistidos=0,
            worker_id="worker-a",
            fencing_token=1,
            numero_tentativa=1,
            estado_final="concluida",
        )


def test_protocolo_expoe_operacao_atomica_sem_metodos_separados() -> None:
    assert hasattr(RepositorioPersistenciaChunking, "persistir_e_concluir")
    assert not hasattr(RepositorioPersistenciaChunking, "persistir_resultado")
    assert not hasattr(RepositorioPersistenciaChunking, "concluir_geracao")


def test_entrada_exige_resultado_de_chunking() -> None:
    posse = PosseChunking(
        geracao_id=1, generation_id="a" * 64, worker_id="worker-a", fencing_token=1, numero_tentativa=1
    )
    with pytest.raises(TypeError, match="ChunkingResult"):
        EntradaPersistenciaChunking(
            posse=posse,
            versao_documento_id=1,
            resultado=object(),  # type: ignore[arg-type]
        )
