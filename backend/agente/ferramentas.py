"""Ferramentas vinculadas à identidade autenticada, sem argumentos de permissão."""

from collections.abc import Callable

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.banco.metadados import tabela_existe
from backend.banco.modelos import Solicitacao, Usuario
from backend.domain import STATUS, normalize
from engenharia_dados.banco.modelos_dados import DimEscolaMt
from engenharia_dados.mcp_dados.executor_sql import executar_sql_leitura

from .contratos import EscolasMunicipio, Evidencia, FerramentasPortal, RecuperadorDocumental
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
                            dados_analiticos=dados_analiticos, localizar_escolas=localizar_escolas)
