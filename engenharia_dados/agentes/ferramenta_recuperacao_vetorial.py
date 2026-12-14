"""Ferramenta RF11 para encaminhar consulta vetorial ao contrato RF05."""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from typing import Any

from engenharia_dados.recuperacao.consulta_vetorial import (
    AdaptadorConsultaVetorial,
    SolicitacaoConsultaVetorial,
)
from engenharia_dados.recuperacao.contratos_recuperacao import (
    EstadoRecuperacao,
    ResultadoRecuperacao,
)

from .contratos_coordenacao import (
    EntradaFerramenta,
    ErroFerramenta,
    EspecificacaoFerramenta,
    ResultadoFerramenta,
    StatusFerramenta,
)


class FerramentaRecuperacaoVetorial:
    """Executa somente a operação vetorial autorizada pelo chamador."""

    nome = "recuperacao_vetorial"
    operacao = "buscar_acervo_vetorial"

    def __init__(
        self,
        executor: Callable[[SolicitacaoConsultaVetorial], ResultadoRecuperacao | Sequence[Any]],
    ) -> None:
        self.executor = executor

    @staticmethod
    def _json_plano(valor: Any) -> Any:
        if isinstance(valor, Mapping):
            return {chave: FerramentaRecuperacaoVetorial._json_plano(item) for chave, item in valor.items()}
        if isinstance(valor, (list, tuple)):
            return [FerramentaRecuperacaoVetorial._json_plano(item) for item in valor]
        return valor

    @staticmethod
    def adaptar_resultado_recuperacao(resultado: ResultadoRecuperacao) -> ResultadoFerramenta:
        estado = resultado.estado
        detalhes = FerramentaRecuperacaoVetorial._json_plano(resultado.detalhes)
        saida = {
            "estado": estado.value,
            "motivo": resultado.motivo,
            "detalhes": detalhes,
        }
        metadados = {
            "estado_recuperacao": estado.value,
            "motivo": resultado.motivo,
            "detalhes": detalhes,
        }
        if estado is EstadoRecuperacao.EVIDENCIA:
            return ResultadoFerramenta(
                status=StatusFerramenta.SUCESSO,
                saida=saida,
                evidencias=resultado.evidencias,
                citacoes=resultado.citacoes,
                metadados=metadados,
            )
        if estado is EstadoRecuperacao.REVISAO_NECESSARIA:
            return ResultadoFerramenta(
                status=StatusFerramenta.REVISAO_HUMANA,
                saida=saida,
                evidencias=resultado.evidencias,
                citacoes=resultado.citacoes,
                candidatas_revisao=resultado.candidatas_revisao,
                erro=ErroFerramenta(
                    "revisao_necessaria",
                    resultado.motivo or "revisao humana necessaria",
                    detalhes=detalhes,
                ),
                metadados=metadados,
            )
        if estado is EstadoRecuperacao.AUSENCIA:
            return ResultadoFerramenta(
                status=StatusFerramenta.SUCESSO,
                saida=saida,
                metadados=metadados,
            )
        if estado is EstadoRecuperacao.CONFLITO:
            return ResultadoFerramenta(
                status=StatusFerramenta.REVISAO_HUMANA,
                saida=saida,
                erro=ErroFerramenta(
                    "conflito_proveniencia",
                    resultado.motivo or "conflito de proveniencia",
                    detalhes=detalhes,
                ),
                metadados=metadados,
            )
        return ResultadoFerramenta(
            status=StatusFerramenta.FALHA,
            saida=saida,
            erro=ErroFerramenta(
                "recuperacao_nao_confiavel",
                resultado.motivo or "recuperacao nao confiavel",
                recuperavel=False,
                detalhes=detalhes,
            ),
            metadados=metadados,
        )

    @staticmethod
    def _adaptar_resultado_recuperacao(resultado: ResultadoRecuperacao) -> ResultadoFerramenta:
        return FerramentaRecuperacaoVetorial.adaptar_resultado_recuperacao(resultado)

    def especificacao(self) -> EspecificacaoFerramenta:
        return EspecificacaoFerramenta(
            nome=self.nome,
            operacoes=(self.operacao,),
            somente_leitura=True,
            schema_entrada={
                "modelo_codigo": {"tipo": "string", "obrigatorio": True},
                "dimensoes": {"tipo": "integer", "minimo": 1, "obrigatorio": True},
                "vetor": {"tipo": "array", "itens": "number", "obrigatorio": True},
                "limite": {"tipo": "integer", "minimo": 1, "maximo": 100},
            },
            schema_saida={
                "estado": "string",
                "motivo": ["string", "null"],
                "detalhes": "object",
                "evidencias": "array",
                "citacoes": "array",
                "candidatas_revisao": "array",
                "trechos": {
                    "tipo": "array",
                    "itens": {
                        "trecho_id": "integer",
                        "conteudo": "string",
                        "identificador": "string",
                        "titulo": ["string", "null"],
                        "url_origem": ["string", "null"],
                        "distancia": "number",
                    },
                }
            },
        )

    def executar(self, entrada: EntradaFerramenta) -> ResultadoFerramenta:
        if not isinstance(entrada, EntradaFerramenta):
            raise TypeError("entrada deve ser EntradaFerramenta")
        if entrada.nome_ferramenta != self.nome or entrada.operacao != self.operacao:
            return ResultadoFerramenta(
                status=StatusFerramenta.FALHA,
                erro=ErroFerramenta("operacao_nao_autorizada", "ferramenta ou operação não autorizada"),
            )
        try:
            argumentos = entrada.argumentos
            vetor = argumentos.get("vetor")
            if not isinstance(vetor, (list, tuple)):
                raise TypeError("vetor deve ser lista JSON")
            solicitacao = SolicitacaoConsultaVetorial(
                modelo_codigo=argumentos["modelo_codigo"],
                dimensoes=argumentos["dimensoes"],
                vetor=tuple(vetor),
                limite=argumentos.get("limite", 5),
            )
            linhas = self.executor(solicitacao)
            if isinstance(linhas, ResultadoRecuperacao):
                return self._adaptar_resultado_recuperacao(linhas)
            trechos = AdaptadorConsultaVetorial.adaptar(linhas)
        except (KeyError, TypeError, ValueError) as exc:
            return ResultadoFerramenta(
                status=StatusFerramenta.FALHA,
                erro=ErroFerramenta("argumentos_invalidos", str(exc), recuperavel=False),
            )
        except RuntimeError:
            return ResultadoFerramenta(
                status=StatusFerramenta.FALHA,
                erro=ErroFerramenta(
                    "executor_indisponivel",
                    "serviço de recuperação indisponível",
                    recuperavel=True,
                ),
            )
        return ResultadoFerramenta(
            status=StatusFerramenta.SUCESSO,
            saida={
                "trechos": [
                    {
                        "trecho_id": trecho.trecho_id,
                        "conteudo": trecho.conteudo,
                        "identificador": trecho.identificador,
                        "titulo": trecho.titulo,
                        "url_origem": trecho.url_origem,
                        "distancia": trecho.distancia,
                    }
                    for trecho in trechos
                ]
            },
        )


def adaptar_resultado_recuperacao(resultado: ResultadoRecuperacao) -> ResultadoFerramenta:
    """Converte um resultado RF05 para o contrato de saída da ferramenta RF11."""
    return FerramentaRecuperacaoVetorial.adaptar_resultado_recuperacao(resultado)
