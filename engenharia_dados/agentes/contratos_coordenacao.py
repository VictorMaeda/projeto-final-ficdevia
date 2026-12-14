"""DTOs e Protocol para coordenação do agente, sem implementação interna."""

from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass, field
from enum import StrEnum
from typing import TYPE_CHECKING, Any, Protocol, runtime_checkable

from engenharia_dados.identidade.serializacao_canonica import canonical_json_bytes

if TYPE_CHECKING:
    from engenharia_dados.recuperacao.contratos_recuperacao import CandidataRevisao

JSONValue = None | bool | int | float | str | list["JSONValue"] | dict[str, "JSONValue"]


class _ImmutableDict(dict):
    def _blocked(self, *_args: Any, **_kwargs: Any) -> None:
        raise TypeError("estrutura JSON imutavel")

    __setitem__ = __delitem__ = clear = pop = popitem = setdefault = update = __ior__ = _blocked


class _ImmutableList(list):
    def _blocked(self, *_args: Any, **_kwargs: Any) -> None:
        raise TypeError("estrutura JSON imutavel")

    __setitem__ = __delitem__ = __iadd__ = __imul__ = append = clear = extend = insert = pop = remove = reverse = sort = _blocked


def _freeze_json(valor: Any) -> Any:
    if isinstance(valor, dict):
        return _ImmutableDict({chave: _freeze_json(item) for chave, item in valor.items()})
    if isinstance(valor, list):
        return _ImmutableList(_freeze_json(item) for item in valor)
    return valor


def _json(valor: Any, nome: str) -> dict[str, JSONValue]:
    if not isinstance(valor, dict):
        raise TypeError(f"{nome} deve ser objeto JSON")
    canonical_json_bytes(valor)
    return _freeze_json(deepcopy(valor))


def _textos(valor: tuple[str, ...], nome: str) -> tuple[str, ...]:
    if not isinstance(valor, tuple) or any(not isinstance(item, str) or not item.strip() for item in valor):
        raise TypeError(f"{nome} deve ser tupla de textos nao vazios")
    if len(set(valor)) != len(valor):
        raise ValueError(f"{nome} nao pode conter duplicidades")
    return valor


class EstadoExecucaoAgente(StrEnum):
    PENDENTE = "pendente"
    EXECUTANDO = "executando"
    CONCLUIDA = "concluida"
    ERRO = "erro"
    REVISAO_HUMANA = "revisao_humana"


class StatusFerramenta(StrEnum):
    SUCESSO = "sucesso"
    FALHA = "falha"
    REVISAO_HUMANA = "revisao_humana"


@dataclass(frozen=True)
class LimitesExecucao:
    max_tentativas: int = 3
    max_chamadas: int = 20
    limite_segundos: int = 120

    def __post_init__(self) -> None:
        for nome in ("max_tentativas", "max_chamadas", "limite_segundos"):
            valor = getattr(self, nome)
            if isinstance(valor, bool) or not isinstance(valor, int) or valor <= 0:
                raise ValueError(f"{nome} deve ser inteiro positivo")


@dataclass(frozen=True)
class EspecificacaoFerramenta:
    nome: str
    operacoes: tuple[str, ...]
    somente_leitura: bool = True
    schema_entrada: dict[str, JSONValue] = field(default_factory=dict)
    schema_saida: dict[str, JSONValue] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not isinstance(self.nome, str) or not self.nome.strip():
            raise ValueError("nome deve ser texto nao vazio")
        _textos(self.operacoes, "operacoes")
        if not isinstance(self.somente_leitura, bool):
            raise TypeError("somente_leitura deve ser booleano")
        object.__setattr__(self, "schema_entrada", _json(self.schema_entrada, "schema_entrada"))
        object.__setattr__(self, "schema_saida", _json(self.schema_saida, "schema_saida"))

    def permite(self, operacao: str) -> bool:
        return isinstance(operacao, str) and operacao in self.operacoes


@dataclass(frozen=True)
class EntradaFerramenta:
    nome_ferramenta: str
    operacao: str
    argumentos: dict[str, JSONValue]
    chave_correlacao: str
    limites: LimitesExecucao = field(default_factory=LimitesExecucao)

    def __post_init__(self) -> None:
        if not isinstance(self.nome_ferramenta, str) or not self.nome_ferramenta.strip():
            raise ValueError("nome_ferramenta deve ser texto nao vazio")
        if not isinstance(self.operacao, str) or not self.operacao.strip():
            raise ValueError("operacao deve ser texto nao vazio")
        if not isinstance(self.chave_correlacao, str) or not self.chave_correlacao.strip():
            raise ValueError("chave_correlacao deve ser texto nao vazio")
        if not isinstance(self.limites, LimitesExecucao):
            raise TypeError("limites deve ser LimitesExecucao")
        object.__setattr__(self, "argumentos", _json(self.argumentos, "argumentos"))


@dataclass(frozen=True)
class ErroFerramenta:
    codigo: str
    mensagem: str
    recuperavel: bool = False
    detalhes: dict[str, JSONValue] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not isinstance(self.codigo, str) or not self.codigo.strip():
            raise ValueError("codigo deve ser texto nao vazio")
        if not isinstance(self.mensagem, str) or not self.mensagem.strip():
            raise ValueError("mensagem deve ser texto nao vazio")
        if not isinstance(self.recuperavel, bool):
            raise TypeError("recuperavel deve ser booleano")
        object.__setattr__(self, "detalhes", _json(self.detalhes, "detalhes"))


@dataclass(frozen=True)
class ResultadoFerramenta:
    status: StatusFerramenta
    saida: dict[str, JSONValue] | None = None
    evidencias: tuple[object, ...] = ()
    citacoes: tuple[object, ...] = ()
    erro: ErroFerramenta | None = None
    metadados: dict[str, JSONValue] = field(default_factory=dict)
    candidatas_revisao: tuple[CandidataRevisao, ...] = ()

    def __post_init__(self) -> None:
        if not isinstance(self.status, StatusFerramenta):
            raise TypeError("status deve ser StatusFerramenta")
        if self.saida is not None:
            object.__setattr__(self, "saida", _json(self.saida, "saida"))
        if (
            not isinstance(self.evidencias, tuple)
            or not isinstance(self.citacoes, tuple)
            or not isinstance(self.candidatas_revisao, tuple)
        ):
            raise TypeError("evidencias, citacoes e candidatas_revisao devem ser tuplas")
        if self.status is StatusFerramenta.SUCESSO and self.erro is not None:
            raise ValueError("sucesso nao pode conter erro")
        if self.status is StatusFerramenta.FALHA and self.erro is None:
            raise ValueError("falha exige erro estruturado")
        if self.status is StatusFerramenta.REVISAO_HUMANA and self.erro is None:
            raise ValueError("revisao humana exige erro/motivo estruturado")
        object.__setattr__(self, "metadados", _json(self.metadados, "metadados"))


@dataclass(frozen=True)
class SnapshotExecucaoAgente:
    tarefa: str
    estado: EstadoExecucaoAgente
    tentativa: int
    chamadas: int
    limites: LimitesExecucao
    checkpoint: dict[str, JSONValue] = field(default_factory=dict)
    erro: ErroFerramenta | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.tarefa, str) or not self.tarefa.strip():
            raise ValueError("tarefa deve ser texto nao vazio")
        if not isinstance(self.estado, EstadoExecucaoAgente) or not isinstance(self.limites, LimitesExecucao):
            raise TypeError("estado ou limites invalidos")
        for nome in ("tentativa", "chamadas"):
            valor = getattr(self, nome)
            if isinstance(valor, bool) or not isinstance(valor, int) or valor < 0:
                raise ValueError(f"{nome} deve ser inteiro nao negativo")
        if self.tentativa > self.limites.max_tentativas or self.chamadas > self.limites.max_chamadas:
            raise ValueError("limite de execucao excedido")
        object.__setattr__(self, "checkpoint", _json(self.checkpoint, "checkpoint"))
        if self.estado is EstadoExecucaoAgente.ERRO and self.erro is None:
            raise ValueError("estado de erro exige erro estruturado")
        if self.estado is EstadoExecucaoAgente.REVISAO_HUMANA and self.erro is None:
            raise ValueError("revisao humana exige erro/motivo estruturado")


@runtime_checkable
class CoordenadorAgente(Protocol):
    def executar(self, entrada: EntradaFerramenta) -> tuple[ResultadoFerramenta, SnapshotExecucaoAgente]: ...
