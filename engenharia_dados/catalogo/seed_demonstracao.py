# Carga de demonstracao estritamente ficticia para validar o fluxo operacional (RF02 -> RF03 -> RF10 -> RF12 -> Gold)
import json
from typing import Any

from sqlalchemy.orm import Session

from backend.banco.repositorios import RepositorioSolicitacao, RepositorioSolicitante
from backend.dominio.seduc.servicos import CodigoServico
from backend.esquemas.solicitacao import NovaSolicitacao, NovoSolicitante
from engenharia_dados.configuracao_dados import ConfiguracaoDados, carregar_configuracao_dados
from engenharia_dados.extracao.estruturador_solicitacao import ProcessadorSolicitacaoDados
from engenharia_dados.pipelines.spark.job_metricas_solicitacoes import (
    consolidar_metricas_solicitacoes,
)
from engenharia_dados.storage.silo_cliente import ProtocoloStorage


def executar_seed_ficticio_operacional(
    sessao: Session,
    storage: ProtocoloStorage,
    *,
    config: ConfiguracaoDados | None = None,
) -> dict[str, Any]:
    """Cria solicitacoes ficticias idempotentes (sem dados reais) e consolida fato_solicitacoes_metricas."""
    cfg = config or carregar_configuracao_dados()
    repo_solicitante = RepositorioSolicitante(sessao)
    repo_solicitacao = RepositorioSolicitacao(sessao)
    proc = ProcessadorSolicitacaoDados(sessao, storage, config=cfg)

    sol_a = repo_solicitante.criar_ou_buscar(
        NovoSolicitante(
            nome="Cidadao Ficticio Demonstracao 01",
            identificador_externo="ficticio-demo-001",
            email="ficticio01@exemplo.invalid",
        )
    )
    sol_b = repo_solicitante.criar_ou_buscar(
        NovoSolicitante(
            nome="Cidadao Ficticio Demonstracao 02",
            identificador_externo="ficticio-demo-002",
            email="ficticio02@exemplo.invalid",
        )
    )

    casos = [
        {
            "solicitante_id": sol_a.id,
            "categoria": CodigoServico.SED01,
            "texto": "Solicito matricula no Ensino Medio em Cuiaba. Contato ficticio CPF 000.000.000-00.",
            "chave": "demo-seduc-001",
            "anexo_nome": "pedido_matricula.txt",
            "anexo_bytes": b"Municipio: Cuiaba\nEtapa: Ensino Medio\nTurno: Matutino\n",
        },
        {
            "solicitante_id": sol_a.id,
            "categoria": CodigoServico.SED07,
            "texto": "Consulta escolas estaduais em Rondonopolis com EJA.",
            "chave": "demo-seduc-002",
            "anexo_nome": "consulta_escolas.json",
            "anexo_bytes": json.dumps(
                {"municipio": "Rondonopolis", "etapa": "EJA"}
            ).encode("utf-8"),
        },
        {
            "solicitante_id": sol_b.id,
            "categoria": CodigoServico.SED02,
            "texto": "Solicito transferencia escolar em Sinop.",
            "chave": "demo-seduc-003",
            "anexo_nome": "pedido_transferencia.json",
            "anexo_bytes": b'{"municipio": "Sinop"}',
        },
    ]

    processadas = 0
    for caso in casos:
        sol = repo_solicitacao.criar(
            NovaSolicitacao(
                solicitante_id=caso["solicitante_id"],
                texto_solicitacao=caso["texto"],
                categoria=caso["categoria"],
                chave_idempotencia=caso["chave"],
            )
        )
        proc.registrar_anexo_idempotente(sol, caso["anexo_nome"], caso["anexo_bytes"])
        proc.processar_solicitacao(sol)
        processadas += 1

    metricas = consolidar_metricas_solicitacoes(sessao)
    return {"solicitacoes_demo": processadas, "metricas_gold": metricas}
