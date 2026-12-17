# controle das mudancas de estado de cada solicitacao (alinhado ao trigger tg_controlar_estado)
from sqlalchemy import text
from sqlalchemy.orm import Session

from backend.banco.modelos import HistoricoEstado, Solicitacao
from backend.esquemas.solicitacao import SituacaoSolicitacao


class ErroTransicaoInvalida(ValueError):
    pass


TRANSICOES_PERMITIDAS: dict[SituacaoSolicitacao, frozenset[SituacaoSolicitacao]] = {
    SituacaoSolicitacao.RECEBIDA: frozenset(
        {
            SituacaoSolicitacao.EM_PROCESSAMENTO,
            SituacaoSolicitacao.AGUARDANDO_COMPLEMENTACAO,
            SituacaoSolicitacao.ERRO_PROCESSAMENTO,
        }
    ),
    SituacaoSolicitacao.EM_PROCESSAMENTO: frozenset(
        {
            SituacaoSolicitacao.AGUARDANDO_REVISAO,
            SituacaoSolicitacao.AGUARDANDO_COMPLEMENTACAO,
            SituacaoSolicitacao.ERRO_PROCESSAMENTO,
        }
    ),
    SituacaoSolicitacao.AGUARDANDO_COMPLEMENTACAO: frozenset(
        {
            SituacaoSolicitacao.EM_PROCESSAMENTO,
            SituacaoSolicitacao.ERRO_PROCESSAMENTO,
        }
    ),
    SituacaoSolicitacao.AGUARDANDO_REVISAO: frozenset(
        {
            SituacaoSolicitacao.APROVADA,
            SituacaoSolicitacao.REPROVADA,
            SituacaoSolicitacao.EM_CORRECAO,
            SituacaoSolicitacao.AGUARDANDO_COMPLEMENTACAO,
        }
    ),
    SituacaoSolicitacao.REPROVADA: frozenset(
        {
            SituacaoSolicitacao.EM_PROCESSAMENTO,
            SituacaoSolicitacao.EM_CORRECAO,
        }
    ),
    SituacaoSolicitacao.EM_CORRECAO: frozenset(
        {
            SituacaoSolicitacao.EM_PROCESSAMENTO,
        }
    ),
    SituacaoSolicitacao.ERRO_PROCESSAMENTO: frozenset(
        {
            SituacaoSolicitacao.EM_PROCESSAMENTO,
        }
    ),
    SituacaoSolicitacao.APROVADA: frozenset(
        {
            SituacaoSolicitacao.RESPONDIDA,
            SituacaoSolicitacao.EM_PROCESSAMENTO,
        }
    ),
    SituacaoSolicitacao.RESPONDIDA: frozenset(
        {
            SituacaoSolicitacao.EM_CORRECAO,
            SituacaoSolicitacao.EM_PROCESSAMENTO,
        }
    ),
}

_ESTADOS_NOVA_VERSAO = frozenset(
    {
        SituacaoSolicitacao.AGUARDANDO_COMPLEMENTACAO,
        SituacaoSolicitacao.REPROVADA,
        SituacaoSolicitacao.EM_CORRECAO,
        SituacaoSolicitacao.APROVADA,
        SituacaoSolicitacao.RESPONDIDA,
    }
)


def validar_transicao(
    situacao_atual: SituacaoSolicitacao | str,
    situacao_nova: SituacaoSolicitacao | str,
) -> None:
    atual = (
        situacao_atual
        if isinstance(situacao_atual, SituacaoSolicitacao)
        else SituacaoSolicitacao(situacao_atual)
    )
    nova = (
        situacao_nova
        if isinstance(situacao_nova, SituacaoSolicitacao)
        else SituacaoSolicitacao(situacao_nova)
    )

    permitidas = TRANSICOES_PERMITIDAS.get(atual, frozenset())
    if nova not in permitidas:
        opcoes = ", ".join(sorted(item.value for item in permitidas))
        raise ErroTransicaoInvalida(
            f"Não é possível mudar de '{atual.value}' para '{nova.value}'. Opcoes validas: {opcoes}."
        )


def exige_nova_versao(
    situacao_atual: SituacaoSolicitacao | str,
    situacao_nova: SituacaoSolicitacao | str,
) -> bool:
    atual = (
        situacao_atual
        if isinstance(situacao_atual, SituacaoSolicitacao)
        else SituacaoSolicitacao(situacao_atual)
    )
    nova = (
        situacao_nova
        if isinstance(situacao_nova, SituacaoSolicitacao)
        else SituacaoSolicitacao(situacao_nova)
    )
    return atual in _ESTADOS_NOVA_VERSAO and nova == SituacaoSolicitacao.EM_PROCESSAMENTO


def trigger_historico_ativo(sessao: Session) -> bool:
    """Detecta se o trigger tg_registrar_estado da migration 001 esta instalado no Postgres."""
    bind = sessao.get_bind()
    if bind.dialect.name != "postgresql":
        return False
    return bool(
        sessao.execute(
            text(
                "SELECT EXISTS ("
                "SELECT 1 FROM pg_trigger t "
                "JOIN pg_class c ON c.oid = t.tgrelid "
                "WHERE c.relname = 'solicitacoes' AND t.tgname = 'tg_registrar_estado' AND NOT t.tgisinternal"
                ")"
            )
        ).scalar()
    )


def trigger_marcar_aprovacao_ativo(sessao: Session) -> bool:
    """Detecta se o trigger tg_marcar_aprovacao da migration 001 esta instalado no Postgres."""
    bind = sessao.get_bind()
    if bind.dialect.name != "postgresql":
        return False
    return bool(
        sessao.execute(
            text(
                "SELECT EXISTS ("
                "SELECT 1 FROM pg_trigger t "
                "JOIN pg_class c ON c.oid = t.tgrelid "
                "WHERE c.relname = 'revisoes_humanas' AND t.tgname = 'tg_marcar_aprovacao' AND NOT t.tgisinternal"
                ")"
            )
        ).scalar()
    )


def definir_contexto_sessao_pg(
    sessao: Session, *, autor_id: str | None = None, motivo: str | None = None
) -> None:
    """Informa app.usuario_id e app.motivo para o trigger tg_registrar_estado no Postgres."""
    bind = sessao.get_bind()
    if bind.dialect.name != "postgresql":
        return
    sessao.execute(
        text("SELECT set_config('app.usuario_id', :autor, true)"),
        {"autor": autor_id or ""},
    )
    sessao.execute(
        text("SELECT set_config('app.motivo', :motivo, true)"),
        {"motivo": motivo or ""},
    )


def mudar_estado(
    sessao: Session,
    solicitacao: Solicitacao,
    situacao_nova: SituacaoSolicitacao | str,
    *,
    motivo: str | None = None,
    autor_id: str | None = None,
) -> HistoricoEstado | None:
    atual = SituacaoSolicitacao(solicitacao.situacao)
    nova = (
        situacao_nova
        if isinstance(situacao_nova, SituacaoSolicitacao)
        else SituacaoSolicitacao(situacao_nova)
    )

    validar_transicao(atual, nova)

    if exige_nova_versao(atual, nova):
        solicitacao.versao_atual += 1

    if motivo:
        from engenharia_dados.extracao.pii import mascarar_pii
        motivo = mascarar_pii(motivo).texto_mascarado
    definir_contexto_sessao_pg(sessao, autor_id=autor_id, motivo=motivo)
    solicitacao.situacao = nova.value

    if trigger_historico_ativo(sessao):
        sessao.flush()
        return None

    registro = HistoricoEstado(
        solicitacao_id=solicitacao.id,
        situacao_anterior=atual.value,
        situacao_nova=nova.value,
        motivo=motivo,
        autor_id=autor_id,
    )
    sessao.add(registro)
    sessao.flush()
    return registro
