"""Ferramentas vinculadas à identidade autenticada, sem argumentos de permissão."""

from collections.abc import Callable

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.banco.metadados import tabela_existe
from backend.banco.modelos import Pendencia, Solicitacao, Usuario
from backend.domain import STATUS, normalize
from engenharia_dados.banco.modelos_dados import DimEscolaMt
from engenharia_dados.mcp_dados.executor_sql import executar_sql_leitura

from .contratos import EscolasMunicipio, Evidencia, FerramentasPortal, RecuperadorDocumental
from .fontes_banco import catalogo_do_banco


def criar_ferramentas(sessao: Session, usuario: Usuario, *,
                     calcular_indicadores: Callable, recuperador: RecuperadorDocumental | None = None) -> FerramentasPortal:
    def catalogo(termo: str) -> list[Evidencia]:
        return catalogo_do_banco(sessao, termo)

    def _pendencias_abertas(solicitacao_id: int) -> list[str]:
        descricoes = list(
            sessao.scalars(
                select(Pendencia.descricao).where(
                    Pendencia.solicitacao_id == solicitacao_id,
                    Pendencia.resolvida_em.is_(None),
                )
            ).all()
        )
        limpas: list[str] = []
        for desc in descricoes:
            texto = (desc or "").strip()
            if texto.startswith("Falha ao ler anexo"):
                limpas.append("Verifique ou reenvie um dos arquivos anexados.")
            elif texto:
                limpas.append(texto)
        return limpas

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
        return {
            "autorizado": True,
            "protocolo": solicitacao.protocolo,
            "categoria": solicitacao.categoria,
            "situacao": STATUS.get(solicitacao.situacao, solicitacao.situacao),
            "codigo_situacao": solicitacao.situacao,
            "pendencias": _pendencias_abertas(solicitacao.id),
            "request_id": str(solicitacao.id),
        }

    def listar_solicitacoes(limite: int = 5) -> list[dict]:
        """Lista resumo seguro dos atendimentos recentes autorizados para o usuário."""
        limite_seguro = max(1, min(int(limite), 10))
        query = select(Solicitacao)
        if usuario.perfil not in {"servidor", "admin"}:
            if usuario.solicitante_id is None:
                return []
            query = query.where(Solicitacao.solicitante_id == usuario.solicitante_id)
        else:
            # Equipe vê solicitações recentes (priorizando as suas se existir vínculo, ou gerais da fila)
            query = query.order_by(Solicitacao.atualizado_em.desc(), Solicitacao.id.desc())
        if usuario.perfil not in {"servidor", "admin"}:
            query = query.order_by(Solicitacao.atualizado_em.desc(), Solicitacao.id.desc())
        registros = list(sessao.scalars(query.limit(limite_seguro)).all())
        return [
            {
                "protocolo": item.protocolo,
                "categoria": item.categoria,
                "situacao": STATUS.get(item.situacao, item.situacao),
                "codigo_situacao": item.situacao,
                "pendencias": _pendencias_abertas(item.id),
                "request_id": str(item.id),
            }
            for item in registros
        ]

    def indicadores() -> dict:
        if usuario.perfil not in {"servidor", "admin"}:
            return {"autorizado": False}
        snapshot = calcular_indicadores(sessao)
        return {"autorizado": True, "total": snapshot["total"], "concluidos": snapshot["completed"],
                "pendentes": snapshot["pending"], "em_revisao": snapshot["review"],
                "gerado_em": snapshot["generated_at"], "versao_dados": snapshot["data_version"]}

    def dados_analiticos(sql: str) -> dict:
        # Somente dados institucionais públicos; registros pessoais não pertencem
        # ao catálogo autorizado. A conexão usa o mesmo banco da sessão do portal.
        bind = sessao.get_bind()
        if bind.dialect.name != "postgresql":
            return {"erro": "Banco analítico indisponível."}
        url = bind.url.set(drivername="postgresql").render_as_string(hide_password=False)
        try:
            return executar_sql_leitura(sql, url, limite=30)
        except ValueError as exc:
            return {"erro": f"{exc} Use listar_tabelas_analiticas() para ver os nomes qualificados."}
        except Exception:
            return {"erro": "Base analítica indisponível."}

    def localizar_escolas(mensagens: list[str], etapa: str) -> EscolasMunicipio | None:
        """Busca no cadastro público do Censo, que não informa saldos de vagas."""
        if not tabela_existe(sessao, "analytics_gold", "dim_escola_mt"):
            return None
        escola = DimEscolaMt
        municipios = sessao.scalars(
            select(escola.no_municipio).where(escola.is_current.is_(True)).distinct()
        ).all()
        # A mensagem mais recente prevalece. Nomes compostos têm prioridade.
        nomes = sorted(municipios, key=len, reverse=True)
        municipio = next((nome for texto in mensagens for nome in nomes
                          if f" {normalize(nome)} " in f" {texto} "), None)
        if not municipio:
            return None
        unidades = []
        if etapa:
            linhas = sessao.execute(
                select(escola.no_entidade, escola.etapas_ofertadas)
                .where(escola.no_municipio == municipio, escola.is_current.is_(True),
                       escola.situacao_funcionamento.in_(("1", "Em Atividade", "Em atividade")),
                       escola.dependencia_adm == "Estadual")
                .order_by(escola.no_entidade)
            )
            unidades = [nome for nome, etapas in linhas if etapa in (etapas or [])]
        return EscolasMunicipio(municipio, tuple(unidades[:3]))

    return FerramentasPortal(catalogo=catalogo, protocolo=protocolo,
                            indicadores=indicadores, recuperador=recuperador,
                            dados_analiticos=dados_analiticos, localizar_escolas=localizar_escolas,
                            listar_solicitacoes=listar_solicitacoes)
