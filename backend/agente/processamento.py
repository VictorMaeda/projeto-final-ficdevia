"""Coordenação persistida de ferramentas do atendimento, com retomada por etapa.

O fluxo escolhe as operações permitidas por tarefa. Estados e aprovação continuam
sob controle do backend. Nenhuma ferramenta deste coordenador publica respostas.
"""

import logging
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.banco.modelos import EventoAuditoria, ExecucaoAgente, Solicitacao


logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class FerramentaProcessamento:
    """Recebe checkpoint JSON e devolve um resultado JSON persistível."""

    nome: str
    executar: Callable[[dict[str, Any]], dict[str, Any]]
    modelo: str | None = None
    versao_prompt: str | None = None


class LimiteProcessamento(RuntimeError):
    pass


class CoordenadorProcessamento:
    """Serializa por solicitação; salva resultados e erros sem duplicar etapas.

    Cada ferramenta roda em savepoint. Falhas de ferramenta são devolvidas como
    estado de execução, permitindo que a rota confirme checkpoint e auditoria.
    Uma interrupção antes do commit é revertida pelo banco e pode ser repetida.
    """

    def __init__(
        self, sessao: Session, solicitacao: Solicitacao, *, autor_id: str, tarefa: str, versao: int
    ):
        self.sessao, self.solicitacao, self.autor_id = sessao, solicitacao, autor_id
        chave = f"{tarefa}:{solicitacao.id}:v{versao}"
        self.execucao = sessao.scalar(
            select(ExecucaoAgente)
            .where(ExecucaoAgente.chave_idempotencia == chave)
            .execution_options(populate_existing=True)
            .with_for_update()
        )
        if self.execucao is None:
            self.execucao = ExecucaoAgente(
                solicitacao_id=solicitacao.id,
                chave_idempotencia=chave,
                tarefa=tarefa,
                checkpoint={"versao": versao, "resultados": {}},
            )
            sessao.add(self.execucao)
            sessao.flush()

    def executar(self, ferramentas: Sequence[FerramentaProcessamento]) -> ExecucaoAgente:
        registro = self.execucao
        if registro.estado in {"concluida", "revisao_humana"}:
            return registro
        if registro.tentativa >= registro.max_tentativas:
            registro.estado, registro.erro = "revisao_humana", "Limite de tentativas atingido."
            registro.finalizado_em = datetime.now(UTC)
            return registro
        registro.tentativa += 1
        registro.estado, registro.erro = "executando", None
        registro.iniciado_em = registro.iniciado_em or datetime.now(UTC)
        checkpoint = dict(registro.checkpoint)
        resultados = dict(checkpoint.get("resultados", {}))
        inicio = time.monotonic()
        ferramenta = None
        try:
            for ferramenta in ferramentas:
                if ferramenta.nome in resultados:
                    continue
                decorrido = checkpoint.get("duracao_ms", 0) / 1000 + time.monotonic() - inicio
                if (
                    registro.chamadas >= registro.max_chamadas
                    or decorrido >= registro.limite_segundos
                ):
                    raise LimiteProcessamento("Limite global de execução atingido.")
                registro.chamadas += 1
                self.sessao.flush()
                with self.sessao.begin_nested():
                    resultado = ferramenta.executar(resultados)
                    if not isinstance(resultado, dict):
                        raise TypeError("Resultado da ferramenta deve ser um objeto JSON.")
                resultados[ferramenta.nome] = resultado
                registro.checkpoint = {
                    **checkpoint,
                    "resultados": resultados,
                    "etapa": ferramenta.nome,
                }
                self.sessao.add(
                    EventoAuditoria(
                        execucao_id=registro.id,
                        protocolo=self.solicitacao.protocolo,
                        etapa=ferramenta.nome,
                        ferramenta=ferramenta.nome,
                        status="concluida",
                        tentativa=registro.tentativa,
                        autor_id=self.autor_id,
                    )
                )
                self.sessao.flush()
            if (
                checkpoint.get("duracao_ms", 0) / 1000 + time.monotonic() - inicio
                >= registro.limite_segundos
            ):
                raise LimiteProcessamento("Limite global de execução atingido.")
            registro.estado = "revisao_humana"
            registro.finalizado_em = datetime.now(UTC)
        except Exception as exc:
            registro.estado = (
                "revisao_humana"
                if isinstance(exc, LimiteProcessamento)
                or registro.tentativa >= registro.max_tentativas
                else "erro"
            )
            if registro.estado == "revisao_humana":
                registro.finalizado_em = datetime.now(UTC)
            # Não persistir mensagens de provedores que possam incluir prompts/credenciais.
            registro.erro = type(exc).__name__
            etapa = ferramenta.nome if ferramenta else None
            logger.warning(
                "Processamento interrompido execucao=%s tentativa=%s etapa=%s erro=%s duracao_ms=%s",
                registro.id, registro.tentativa, etapa, registro.erro, int((time.monotonic() - inicio) * 1000),
            )
            self.sessao.add(
                EventoAuditoria(
                    execucao_id=registro.id,
                    protocolo=self.solicitacao.protocolo,
                    etapa="coordenar_atendimento",
                    ferramenta="coordenador_processamento",
                    status="falha",
                    tentativa=registro.tentativa,
                    autor_id=self.autor_id,
                    erro=registro.erro,
                    modelo=ferramenta.modelo if ferramenta else None,
                    versao_prompt=ferramenta.versao_prompt if ferramenta else None,
                    duracao_ms=int((time.monotonic() - inicio) * 1000),
                    detalhes={"etapa_interrompida": etapa},
                )
            )
        registro.checkpoint = {
            **registro.checkpoint,
            "duracao_ms": checkpoint.get("duracao_ms", 0) + int((time.monotonic() - inicio) * 1000),
        }
        registro.atualizado_em = datetime.now(UTC)
        self.sessao.flush()
        return registro
