"""Ferramentas vinculadas à identidade autenticada, sem argumentos de permissão."""

from collections.abc import Callable

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.banco.modelos import Solicitacao, Usuario
from backend.domain import STATUS

from .contratos import Evidencia, FerramentasPortal, RecuperadorDocumental
from .fontes_banco import catalogo_do_banco


def criar_ferramentas(sessao: Session, usuario: Usuario, *,
                     calcular_indicadores: Callable, recuperador: RecuperadorDocumental | None = None) -> FerramentasPortal:
    def catalogo(termo: str) -> list[Evidencia]:
        return catalogo_do_banco(sessao, termo)

    def protocolo(numero: str) -> dict:
        query = select(Solicitacao).where(Solicitacao.protocolo == numero.strip().upper())
        if usuario.perfil not in {"servidor", "admin"}:
            # Mesmo quem não tem solicitante associado não pode consultar outra pessoa.
            if usuario.solicitante_id is None:
                return {"autorizado": False}
            query = query.where(Solicitacao.solicitante_id == usuario.solicitante_id)
        solicitacao = sessao.scalar(query)
        if solicitacao is None:
            return {"autorizado": False}
        return {"autorizado": True, "protocolo": solicitacao.protocolo,
                "situacao": STATUS.get(solicitacao.situacao, solicitacao.situacao),
                "request_id": str(solicitacao.id)}

    def indicadores() -> dict:
        if usuario.perfil not in {"servidor", "admin"}:
            return {"autorizado": False}
        snapshot = calcular_indicadores(sessao)
        return {"autorizado": True, "total": snapshot["total"], "concluidos": snapshot["completed"],
                "pendentes": snapshot["pending"], "em_revisao": snapshot["review"],
                "gerado_em": snapshot["generated_at"], "versao_dados": snapshot["data_version"]}

    return FerramentasPortal(catalogo=catalogo, protocolo=protocolo,
                            indicadores=indicadores, recuperador=recuperador)
