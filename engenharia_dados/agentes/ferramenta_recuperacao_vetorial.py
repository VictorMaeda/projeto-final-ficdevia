"""Ferramenta RF11 para encaminhar consulta vetorial ao contrato RF05."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from typing import Any

from engenharia_dados.recuperacao.consulta_vetorial import (
    AdaptadorConsultaVetorial,
    SolicitacaoConsultaVetorial,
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

    def __init__(self, executor: Callable[[SolicitacaoConsultaVetorial], Sequence[Any]]) -> None:
        self.executor = executor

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
