# funcoes base de leitura e gravacao no banco operacional
from datetime import UTC, datetime
from uuid import uuid4

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.banco.modelos import (
    DicionarioRespostaTabela,
    EventoAuditoria,
    HistoricoEstado,
    RevisaoHumana,
    Solicitacao,
    Solicitante,
)
from backend.dominio.seduc.servicos import CodigoServico
from backend.esquemas.auditoria import NovoEventoAuditoria, StatusEtapa
from backend.esquemas.dicionario_resposta import (
    DadosRevisao,
    DecisaoRevisao,
    DicionarioResposta,
    RespostaPublica,
)
from backend.esquemas.solicitacao import (
    NovaSolicitacao,
    NovoSolicitante,
    SituacaoSolicitacao,
)
from backend.servicos.estados import (
    definir_contexto_sessao_pg,
    mudar_estado,
    trigger_historico_ativo,
)


class ErroAcessoNegado(PermissionError):
    pass


class ErroNaoEncontrado(LookupError):
    pass


def gerar_protocolo(sessao: Session, *, ano: int | None = None) -> str:
    ano_atual = ano or datetime.now(UTC).year
    total = sessao.scalar(select(func.count(Solicitacao.id))) or 0
    sufixo = uuid4().hex[:4].upper()
    return f"SEDUC-{ano_atual}-{total + 1:06d}-{sufixo}"


class RepositorioSolicitante:
    def __init__(self, sessao: Session) -> None:
        self.sessao = sessao

    def criar_ou_buscar(self, dados: NovoSolicitante) -> Solicitante:
        existente = self.sessao.scalar(
            select(Solicitante).where(
                Solicitante.identificador_externo == dados.identificador_externo
            )
        )
        if existente is not None:
            return existente

        solicitante = Solicitante(
            nome=dados.nome,
            identificador_externo=dados.identificador_externo,
            email=dados.email,
            telefone=dados.telefone,
            perfil=dados.perfil.value,
        )
        self.sessao.add(solicitante)
        self.sessao.flush()
        return solicitante


class RepositorioSolicitacao:
    def __init__(self, sessao: Session) -> None:
        self.sessao = sessao

    def criar(self, dados: NovaSolicitacao, *, autor_id: str | None = None) -> Solicitacao:
        if dados.chave_idempotencia:
            existente = self.sessao.scalar(
                select(Solicitacao).where(
                    Solicitacao.chave_idempotencia == dados.chave_idempotencia
                )
            )
            if existente is not None:
                return existente

        protocolo = gerar_protocolo(self.sessao)
        servico_codigo = (
            dados.categoria.value if dados.categoria != CodigoServico.OUTROS else None
        )
        definir_contexto_sessao_pg(
            self.sessao,
            autor_id=autor_id or str(dados.solicitante_id),
            motivo="Solicitacao recebida",
        )
        solicitacao = Solicitacao(
            protocolo=protocolo,
            solicitante_id=dados.solicitante_id,
            categoria=dados.categoria.value,
            servico_codigo=servico_codigo,
            situacao=SituacaoSolicitacao.RECEBIDA.value,
            canal_origem=dados.canal_origem,
            texto_solicitacao=dados.texto_solicitacao,
            chave_idempotencia=dados.chave_idempotencia,
            versao_atual=1,
        )
        self.sessao.add(solicitacao)
        self.sessao.flush()

        if not trigger_historico_ativo(self.sessao):
            historico = HistoricoEstado(
                solicitacao_id=solicitacao.id,
                situacao_anterior=None,
                situacao_nova=SituacaoSolicitacao.RECEBIDA.value,
                motivo="Solicitacao recebida",
                autor_id=autor_id or str(dados.solicitante_id),
            )
            self.sessao.add(historico)
            self.sessao.flush()
        return solicitacao

    def buscar_por_protocolo(
        self,
        protocolo: str,
        *,
        solicitante_id: int | None = None,
    ) -> Solicitacao:
        solicitacao = self.sessao.scalar(
            select(Solicitacao).where(Solicitacao.protocolo == protocolo)
        )
        if solicitacao is None:
            raise ErroNaoEncontrado(f"Protocolo '{protocolo}' nao encontrado.")

        if solicitante_id is not None and solicitacao.solicitante_id != solicitante_id:
            raise ErroAcessoNegado(f"Usuario {solicitante_id} nao pode acessar '{protocolo}'.")
        return solicitacao

    def listar_do_solicitante(self, solicitante_id: int) -> list[Solicitacao]:
        consulta = (
            select(Solicitacao)
            .where(Solicitacao.solicitante_id == solicitante_id)
            .order_by(Solicitacao.criado_em.desc())
        )
        return list(self.sessao.scalars(consulta).all())


class RepositorioDicionario:
    def __init__(self, sessao: Session) -> None:
        self.sessao = sessao

    def salvar_versao(
        self,
        solicitacao: Solicitacao,
        dicionario: DicionarioResposta,
    ) -> DicionarioRespostaTabela:
        if dicionario.protocolo != solicitacao.protocolo:
            raise ValueError("Protocolo do dicionario diferente do protocolo da solicitacao.")

        validado = DicionarioResposta.model_validate(dicionario.model_dump())
        existente = self.sessao.scalar(
            select(DicionarioRespostaTabela).where(
                DicionarioRespostaTabela.solicitacao_id == solicitacao.id,
                DicionarioRespostaTabela.versao == validado.versao,
            )
        )
        if existente is not None:
            raise ValueError(
                f"A versao {validado.versao} ja foi salva para '{solicitacao.protocolo}'."
            )

        registro = DicionarioRespostaTabela(
            solicitacao_id=solicitacao.id,
            versao=validado.versao,
            versao_esquema=validado.versao_esquema,
            categoria=validado.categoria.value,
            situacao=validado.situacao.value,
            dados_json=validado.model_dump(mode="json"),
            publicavel=validado.pode_publicar(),
        )
        self.sessao.add(registro)
        solicitacao.versao_atual = validado.versao
        self.sessao.flush()
        return registro

    def buscar_versao(
        self,
        solicitacao: Solicitacao,
        *,
        versao: int | None = None,
    ) -> DicionarioRespostaTabela:
        numero_versao = versao if versao is not None else solicitacao.versao_atual
        registro = self.sessao.scalar(
            select(DicionarioRespostaTabela).where(
                DicionarioRespostaTabela.solicitacao_id == solicitacao.id,
                DicionarioRespostaTabela.versao == numero_versao,
            )
        )
        if registro is None:
            raise ErroNaoEncontrado(
                f"Versao {numero_versao} nao encontrada para '{solicitacao.protocolo}'."
            )
        return registro

    def registrar_revisao(
        self,
        solicitacao: Solicitacao,
        *,
        decisao: DecisaoRevisao,
        revisor_id: str,
        revisor_nome: str | None = None,
        justificativa: str | None = None,
        minuta_editada: str | None = None,
        versao: int | None = None,
    ) -> tuple[DicionarioResposta, RevisaoHumana]:
        if SituacaoSolicitacao(solicitacao.situacao) != SituacaoSolicitacao.AGUARDANDO_REVISAO:
            raise ValueError(
                f"A solicitacao precisa estar aguardando revisao, mas esta em '{solicitacao.situacao}'."
            )

        registro_dic = self.buscar_versao(solicitacao, versao=versao)
        dic_atual = DicionarioResposta.model_validate(registro_dic.dados_json)
        agora = datetime.now(UTC)

        destinos = {
            DecisaoRevisao.APROVADA: SituacaoSolicitacao.APROVADA,
            DecisaoRevisao.REPROVADA: SituacaoSolicitacao.REPROVADA,
            DecisaoRevisao.CORRECAO: SituacaoSolicitacao.EM_CORRECAO,
        }
        nova_situacao = destinos[decisao]

        dados_revisao = DadosRevisao(
            decisao=decisao,
            revisor_id=revisor_id,
            revisor_nome=revisor_nome,
            data_revisao=agora,
            justificativa=justificativa,
            versao_revisada=dic_atual.versao,
        )

        conteudo = dic_atual.model_dump()
        if minuta_editada is not None:
            conteudo["minuta_resposta"] = minuta_editada
            conteudo["resposta_publica"] = minuta_editada
        elif decisao == DecisaoRevisao.APROVADA and not conteudo.get("resposta_publica"):
            conteudo["resposta_publica"] = conteudo.get("minuta_resposta")
        conteudo["situacao"] = nova_situacao
        conteudo["revisao"] = dados_revisao.model_dump()

        dic_atualizado = DicionarioResposta.model_validate(conteudo)

        # Atualiza dados_json (com resposta_publica) antes de inserir RevisaoHumana,
        # respeitando tg_proteger_dicionario e tg_validar_revisao no Postgres.
        registro_dic.situacao = nova_situacao.value
        registro_dic.dados_json = dic_atualizado.model_dump(mode="json")
        self.sessao.flush()

        revisao_salva = RevisaoHumana(
            solicitacao_id=solicitacao.id,
            dicionario_id=registro_dic.id,
            decisao=decisao.value,
            revisor_id=revisor_id,
            revisor_nome=revisor_nome,
            justificativa=justificativa,
            versao_revisada=dic_atualizado.versao,
            criado_em=agora,
        )
        self.sessao.add(revisao_salva)
        self.sessao.flush()

        # No Postgres tg_marcar_aprovacao atualiza publicavel automaticamente;
        # em outros dialetos garantimos o mesmo estado apos a revisao existir.
        if self.sessao.get_bind().dialect.name != "postgresql":
            registro_dic.publicavel = dic_atualizado.pode_publicar()
            self.sessao.flush()
        else:
            self.sessao.refresh(registro_dic)

        mudar_estado(
            self.sessao,
            solicitacao,
            nova_situacao,
            motivo=justificativa or f"Revisao: {decisao.value}",
            autor_id=revisor_id,
        )

        RepositorioAuditoria(self.sessao).registrar_evento(
            NovoEventoAuditoria(
                protocolo=solicitacao.protocolo,
                etapa="revisao_humana",
                status=StatusEtapa.CONCLUIDA,
                autor_id=revisor_id,
                decisao_humana=decisao.value,
                detalhes={"versao_revisada": dic_atualizado.versao},
            )
        )
        self.sessao.flush()
        return dic_atualizado, revisao_salva

    def buscar_resposta_publica(
        self,
        protocolo: str,
        *,
        solicitante_id: int | None = None,
    ) -> RespostaPublica | None:
        solicitacao = RepositorioSolicitacao(self.sessao).buscar_por_protocolo(
            protocolo, solicitante_id=solicitante_id
        )

        registro_dic = self.sessao.scalar(
            select(DicionarioRespostaTabela).where(
                DicionarioRespostaTabela.solicitacao_id == solicitacao.id,
                DicionarioRespostaTabela.versao == solicitacao.versao_atual,
            )
        )
        if registro_dic is None or not registro_dic.publicavel:
            return None

        dicionario = DicionarioResposta.model_validate(registro_dic.dados_json)
        if not dicionario.pode_publicar():
            return None
        return RespostaPublica.montar_do_dicionario(dicionario)


class RepositorioAuditoria:
    def __init__(self, sessao: Session) -> None:
        self.sessao = sessao

    def registrar_evento(self, evento: NovoEventoAuditoria) -> EventoAuditoria:
        registro = EventoAuditoria(
            execucao_id=evento.execucao_id,
            protocolo=evento.protocolo,
            etapa=evento.etapa,
            status=evento.status.value,
            ferramenta=evento.ferramenta,
            fontes=list(evento.fontes),
            modelo=evento.modelo,
            versao_prompt=evento.versao_prompt,
            duracao_ms=evento.duracao_ms,
            tentativa=evento.tentativa,
            erro=evento.erro,
            autor_id=evento.autor_id,
            decisao_humana=evento.decisao_humana,
            detalhes=dict(evento.detalhes),
        )
        self.sessao.add(registro)
        self.sessao.flush()
        return registro
