# controle das mudancas de estado de cada solicitacao
from sqlalchemy.orm import Session

from engenharia_dados.banco.modelos import HistoricoEstado, Solicitacao
from engenharia_dados.esquemas.solicitacao import SituacaoSolicitacao


class ErroTransicaoInvalida(ValueError):
    pass


TRANSICOES_PERMITIDAS: dict[SituacaoSolicitacao, frozenset[SituacaoSolicitacao]] = {
    SituacaoSolicitacao.RECEBIDA: frozenset(
        {
            SituacaoSolicitacao.EM_PROCESSAMENTO,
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
            SituacaoSolicitacao.AGUARDANDO_REVISAO,
        }
    ),
    SituacaoSolicitacao.RESPONDIDA: frozenset(
        {
            SituacaoSolicitacao.EM_CORRECAO,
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
            f"Nao pode mudar de '{atual.value}' para '{nova.value}'. Opcoes validas: {opcoes}."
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
    return atual in _ESTADOS_NOVA_VERSAO and nova in (
        SituacaoSolicitacao.EM_PROCESSAMENTO,
        SituacaoSolicitacao.AGUARDANDO_REVISAO,
    )


def mudar_estado(
    sessao: Session,
    solicitacao: Solicitacao,
    situacao_nova: SituacaoSolicitacao | str,
    *,
    motivo: str | None = None,
    autor_id: str | None = None,
) -> HistoricoEstado:
    atual = SituacaoSolicitacao(solicitacao.situacao)
    nova = (
        situacao_nova
        if isinstance(situacao_nova, SituacaoSolicitacao)
        else SituacaoSolicitacao(situacao_nova)
    )

    validar_transicao(atual, nova)

    if exige_nova_versao(atual, nova):
        solicitacao.versao_atual += 1

    solicitacao.situacao = nova.value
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
