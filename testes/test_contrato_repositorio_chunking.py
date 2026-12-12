from __future__ import annotations

from dataclasses import FrozenInstanceError

import pytest

from engenharia_dados.banco.contratos_repositorio_chunking import (
    EntradaPersistenciaChunking,
    PosseChunking,
    ResultadoPersistenciaChunking,
)


def test_posse_chunking_e_entrada_sao_imutaveis() -> None:
    posse = PosseChunking(geracao_id=1, worker_id="worker-a", fencing_token=2)
    with pytest.raises(FrozenInstanceError):
        posse.worker_id = "worker-b"  # type: ignore[misc]


@pytest.mark.parametrize(
    ("campo", "valor"),
    [("geracao_id", 0), ("fencing_token", 0), ("worker_id", "")],
)
def test_posse_rejeita_identificadores_invalidos(campo: str, valor: object) -> None:
    valores: dict[str, object] = {
        "geracao_id": 1,
        "worker_id": "worker-a",
        "fencing_token": 1,
    }
    valores[campo] = valor
    with pytest.raises(ValueError):
        PosseChunking(**valores)  # type: ignore[arg-type]


def test_resultado_rejeita_contagens_negativas() -> None:
    with pytest.raises(ValueError, match="spans_persistidos"):
        ResultadoPersistenciaChunking(
            geracao_id=1,
            generation_id="generation",
            versao_documento_id=1,
            chunks_persistidos=0,
            spans_persistidos=-1,
        )


def test_entrada_exige_resultado_de_chunking() -> None:
    posse = PosseChunking(geracao_id=1, worker_id="worker-a", fencing_token=1)
    with pytest.raises(TypeError, match="ChunkingResult"):
        EntradaPersistenciaChunking(
            posse=posse,
            versao_documento_id=1,
            resultado=object(),  # type: ignore[arg-type]
        )
