"""Autenticação real, hash de senhas, sessões persistentes e gestão de contas."""

import hashlib
import hmac
import secrets
from datetime import UTC, datetime, timedelta
from uuid import uuid4

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.banco.modelos import SessaoUsuario, Solicitante, Usuario
from backend.configuracao import Configuracao
from backend.esquemas.solicitacao import PerfilUsuario

PERFIS_HUMANOS = {PerfilUsuario.CIDADAO.value, PerfilUsuario.SERVIDOR.value, PerfilUsuario.ADMIN.value}
PERFIS_CRIADOS_POR_ADMIN = {PerfilUsuario.SERVIDOR.value, PerfilUsuario.ADMIN.value}

CONTAS_DEMO_DEV = (
    ("demo-cidadao", "Ana Oliveira", "cidadao@demo.local", "demo1234", PerfilUsuario.CIDADAO.value),
    ("demo-servidor", "Clara Mendes", "servidor@demo.local", "demo1234", PerfilUsuario.SERVIDOR.value),
    ("demo-admin", "Rafael Costa", "admin@demo.local", "demo1234", PerfilUsuario.ADMIN.value),
)


def gerar_hash_senha(senha: str) -> str:
    salt = secrets.token_bytes(16)
    derivada = hashlib.scrypt(senha.encode("utf-8"), salt=salt, n=2**14, r=8, p=1, dklen=32)
    return f"scrypt${salt.hex()}${derivada.hex()}"


def verificar_senha(senha: str, senha_hash: str | None) -> bool:
    if not senha_hash or not senha_hash.startswith("scrypt$"):
        return False
    partes = senha_hash.split("$")
    if len(partes) != 3:
        return False
    _, salt_hex, hash_hex = partes
    try:
        salt = bytes.fromhex(salt_hex)
        esperado = bytes.fromhex(hash_hex)
    except ValueError:
        return False
    calculado = hashlib.scrypt(senha.encode("utf-8"), salt=salt, n=2**14, r=8, p=1, dklen=32)
    return hmac.compare_digest(calculado, esperado)


def hash_token_sessao(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def iniciais_nome(nome: str) -> str:
    partes = [p for p in nome.strip().split() if p]
    if not partes:
        return "US"
    if len(partes) == 1:
        return partes[0][:2].upper()
    return (partes[0][0] + partes[-1][0]).upper()


def serializar_usuario(usuario: Usuario) -> dict[str, object]:
    rotulos = {
        PerfilUsuario.CIDADAO.value: "Cidadão",
        PerfilUsuario.SERVIDOR.value: "Servidor",
        PerfilUsuario.ADMIN.value: "Administrador",
    }
    return {
        "id": usuario.id,
        "name": usuario.nome,
        "email": usuario.email,
        "phone": usuario.telefone,
        "role": usuario.perfil,
        "label": rotulos.get(usuario.perfil, usuario.perfil),
        "initials": iniciais_nome(usuario.nome),
        "active": usuario.ativo,
        "solicitante_id": usuario.solicitante_id,
        "created_at": usuario.criado_em.isoformat() if usuario.criado_em else None,
    }


def buscar_usuario_por_email(sessao: Session, email: str) -> Usuario | None:
    normalizado = email.strip().lower()
    return sessao.scalar(select(Usuario).where(func.lower(Usuario.email) == normalizado))


def criar_usuario(
    sessao: Session,
    *,
    nome: str,
    email: str,
    senha: str,
    perfil: str,
    telefone: str | None = None,
    criado_por: str | None = None,
    usuario_id: str | None = None,
) -> Usuario:
    if perfil not in PERFIS_HUMANOS:
        raise ValueError("Perfil inválido.")
    nome_limpo = nome.strip()
    email_limpo = email.strip().lower()
    if len(nome_limpo) < 2:
        raise ValueError("Informe o nome completo.")
    if "@" not in email_limpo or len(email_limpo) < 5:
        raise ValueError("Informe um e-mail válido.")
    if len(senha) < 8:
        raise ValueError("A senha deve ter pelo menos 8 caracteres.")
    if buscar_usuario_por_email(sessao, email_limpo) is not None:
        raise ValueError("Já existe uma conta cadastrada com este e-mail.")

    uid = usuario_id or f"usr-{uuid4().hex[:12]}"
    telefone_limpo = telefone.strip()[:30] if telefone and telefone.strip() else None

    solicitante = Solicitante(
        nome=nome_limpo,
        identificador_externo=uid,
        email=email_limpo,
        telefone=telefone_limpo,
        perfil=perfil,
    )
    sessao.add(solicitante)
    sessao.flush()

    usuario = Usuario(
        id=uid,
        nome=nome_limpo,
        email=email_limpo,
        telefone=telefone_limpo,
        perfil=perfil,
        solicitante_id=solicitante.id,
        senha_hash=gerar_hash_senha(senha),
        ativo=True,
        criado_por=criado_por,
    )
    sessao.add(usuario)
    sessao.flush()
    return usuario


def criar_sessao_usuario(sessao: Session, usuario: Usuario, *, horas: int = 8) -> str:
    token = secrets.token_urlsafe(32)
    agora = datetime.now(UTC)
    registro = SessaoUsuario(
        token_hash=hash_token_sessao(token),
        usuario_id=usuario.id,
        criado_em=agora,
        expira_em=agora + timedelta(hours=horas),
    )
    sessao.add(registro)
    sessao.flush()
    return token


def obter_usuario_da_sessao(sessao: Session, token: str | None) -> Usuario | None:
    if not token:
        return None
    return sessao.scalar(
        select(Usuario)
        .join(SessaoUsuario, SessaoUsuario.usuario_id == Usuario.id)
        .where(
            SessaoUsuario.token_hash == hash_token_sessao(token),
            SessaoUsuario.revogado_em.is_(None),
            SessaoUsuario.expira_em > datetime.now(UTC),
            Usuario.ativo.is_(True),
        )
    )


def revogar_sessao(sessao: Session, token: str | None) -> None:
    if not token:
        return
    registro = sessao.get(SessaoUsuario, hash_token_sessao(token))
    if registro is not None and registro.revogado_em is None:
        registro.revogado_em = datetime.now(UTC)
        sessao.flush()


def revogar_todas_sessoes_usuario(sessao: Session, usuario_id: str) -> int:
    agora = datetime.now(UTC)
    ativas = list(
        sessao.scalars(
            select(SessaoUsuario).where(
                SessaoUsuario.usuario_id == usuario_id,
                SessaoUsuario.revogado_em.is_(None),
            )
        ).all()
    )
    for item in ativas:
        item.revogado_em = agora
    if ativas:
        sessao.flush()
    return len(ativas)


def garantir_contas_iniciais(sessao: Session, config: Configuracao) -> None:
    """Garante o administrador inicial unico (via .env) e, em dev, as 3 contas de exemplo."""
    existe_admin = sessao.scalar(
        select(func.count(Usuario.id)).where(Usuario.perfil == PerfilUsuario.ADMIN.value)
    )
    if not existe_admin and config.admin_email and config.admin_senha:
        if buscar_usuario_por_email(sessao, config.admin_email) is None:
            criar_usuario(
                sessao,
                nome=config.admin_nome,
                email=config.admin_email,
                senha=config.admin_senha,
                perfil=PerfilUsuario.ADMIN.value,
                usuario_id="admin-inicial",
            )

    if config.ativar_contas_demo:
        for uid, nome, email, senha, perfil in CONTAS_DEMO_DEV:
            if buscar_usuario_por_email(sessao, email) is None and sessao.get(Usuario, uid) is None:
                criar_usuario(
                    sessao,
                    nome=nome,
                    email=email,
                    senha=senha,
                    perfil=perfil,
                    usuario_id=uid,
                )
