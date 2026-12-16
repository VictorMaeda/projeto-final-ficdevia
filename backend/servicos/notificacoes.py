"""Servico de notificacoes individuais por usuario sobre alteracoes de demandas."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.banco.modelos import Notificacao, Solicitacao, Usuario
from backend.esquemas.solicitacao import PerfilUsuario

PERFIS_EQUIPE = (PerfilUsuario.SERVIDOR.value, PerfilUsuario.ADMIN.value)


def _iso(dt: datetime | None) -> str | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=UTC)
    return dt.isoformat()


def serializar_notificacao(item: Notificacao) -> dict[str, Any]:
    return {
        "id": item.id,
        "type": item.tipo,
        "title": item.titulo,
        "message": item.mensagem,
        "link": item.link or "",
        "protocol": item.protocolo or "",
        "read": item.lida_em is not None,
        "read_at": _iso(item.lida_em),
        "created_at": _iso(item.criado_em),
    }


def notificar_usuario(
    sessao: Session,
    *,
    usuario_id: str,
    tipo: str,
    titulo: str,
    mensagem: str,
    link: str | None = None,
    protocolo: str | None = None,
) -> Notificacao:
    registro = Notificacao(
        usuario_id=usuario_id,
        tipo=tipo[:40],
        titulo=titulo.strip()[:200],
        mensagem=mensagem.strip(),
        link=link[:255] if link else None,
        protocolo=protocolo[:64] if protocolo else None,
    )
    sessao.add(registro)
    sessao.flush()
    return registro


def notificar_solicitante(
    sessao: Session,
    solicitacao: Solicitacao,
    *,
    tipo: str,
    titulo: str,
    mensagem: str,
    link: str | None = None,
) -> Notificacao | None:
    usuario = sessao.scalar(
        select(Usuario).where(
            Usuario.solicitante_id == solicitacao.solicitante_id,
            Usuario.ativo.is_(True),
        )
    )
    if usuario is None:
        return None
    return notificar_usuario(
        sessao,
        usuario_id=usuario.id,
        tipo=tipo,
        titulo=titulo,
        mensagem=mensagem,
        link=link or f"#/solicitacao/{solicitacao.id}",
        protocolo=solicitacao.protocolo,
    )


def notificar_equipe(
    sessao: Session,
    *,
    tipo: str,
    titulo: str,
    mensagem: str,
    link: str | None = None,
    protocolo: str | None = None,
    excluir_usuario_id: str | None = None,
) -> list[Notificacao]:
    consulta = select(Usuario).where(
        Usuario.perfil.in_(PERFIS_EQUIPE),
        Usuario.ativo.is_(True),
    )
    if excluir_usuario_id:
        consulta = consulta.where(Usuario.id != excluir_usuario_id)
    destinatarios = list(sessao.scalars(consulta).all())
    criadas: list[Notificacao] = []
    for dest in destinatarios:
        criadas.append(
            Notificacao(
                usuario_id=dest.id,
                tipo=tipo[:40],
                titulo=titulo.strip()[:200],
                mensagem=mensagem.strip(),
                link=link[:255] if link else None,
                protocolo=protocolo[:64] if protocolo else None,
            )
        )
    if criadas:
        sessao.add_all(criadas)
        sessao.flush()
    return criadas


def listar_notificacoes(
    sessao: Session,
    usuario_id: str,
    *,
    apenas_nao_lidas: bool = False,
    limite: int = 50,
) -> dict[str, Any]:
    limite_seguro = max(1, min(int(limite), 100))
    consulta = select(Notificacao).where(Notificacao.usuario_id == usuario_id)
    if apenas_nao_lidas:
        consulta = consulta.where(Notificacao.lida_em.is_(None))
    itens = list(
        sessao.scalars(
            consulta.order_by(Notificacao.criado_em.desc(), Notificacao.id.desc()).limit(limite_seguro)
        ).all()
    )
    nao_lidas = (
        sessao.scalar(
            select(func.count(Notificacao.id)).where(
                Notificacao.usuario_id == usuario_id,
                Notificacao.lida_em.is_(None),
            )
        )
        or 0
    )
    return {
        "items": [serializar_notificacao(item) for item in itens],
        "unread_count": int(nao_lidas),
    }


def marcar_notificacao_lida(
    sessao: Session,
    usuario_id: str,
    notificacao_id: int,
) -> Notificacao | None:
    item = sessao.scalar(
        select(Notificacao).where(
            Notificacao.id == notificacao_id,
            Notificacao.usuario_id == usuario_id,
        )
    )
    if item is None:
        return None
    if item.lida_em is None:
        item.lida_em = datetime.now(UTC)
        sessao.flush()
    return item


def marcar_todas_lidas(sessao: Session, usuario_id: str) -> int:
    agora = datetime.now(UTC)
    pendentes = list(
        sessao.scalars(
            select(Notificacao).where(
                Notificacao.usuario_id == usuario_id,
                Notificacao.lida_em.is_(None),
            )
        ).all()
    )
    for item in pendentes:
        item.lida_em = agora
    if pendentes:
        sessao.flush()
    return len(pendentes)
