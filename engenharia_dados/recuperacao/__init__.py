"""Contratos puros para a recuperação contextual do RF05."""

from .adaptador_embeddings import AdaptadorEmbeddings
from .adaptador_evidencia import (
    CandidatoInelegivel,
    SnapshotEvidenciaRecuperacao,
    adaptar_snapshot_evidencia,
)
from .adaptador_ferramenta import adaptar_resultado_ferramenta_recuperacao
from .adaptador_proveniencia_trechos import promover_trechos_com_proveniencia
from .adaptador_trechos_vetoriais import adaptar_trechos_vetoriais
from .consulta_vetorial import (
    AdaptadorConsultaVetorial,
    SolicitacaoConsultaVetorial,
    TrechoVetorial,
)
from .contratos_embeddings import ErroContratoEmbedding, RespostaEmbeddings, SolicitacaoEmbedding
from .contratos_recuperacao import (
    CandidataRevisao,
    CitacaoRecuperada,
    EntradaRecuperacao,
    EstadoRecuperacao,
    EvidenciaRecuperada,
    MotivoRevisao,
    Recuperador,
    ResultadoRecuperacao,
)
from .executor_postgres import ExecutorRecuperacaoPostgreSQL
from .politica_elegibilidade import (
    DecisaoElegibilidade,
    MotivoElegibilidade,
    SnapshotElegibilidade,
    avaliar_elegibilidade,
)
from .recuperador_vetorial import RecuperadorVetorialMemoria
from .resposta_fundamentada import RespostaFundamentada, construir_resposta_fundamentada
from .selecao import selecionar_evidencias

__all__ = [
    "AdaptadorConsultaVetorial",
    "AdaptadorEmbeddings",
    "CandidataRevisao",
    "CandidatoInelegivel",
    "CitacaoRecuperada",
    "DecisaoElegibilidade",
    "EntradaRecuperacao",
    "ErroContratoEmbedding",
    "EstadoRecuperacao",
    "EvidenciaRecuperada",
    "ExecutorRecuperacaoPostgreSQL",
    "MotivoElegibilidade",
    "MotivoRevisao",
    "Recuperador",
    "RecuperadorVetorialMemoria",
    "RespostaEmbeddings",
    "RespostaFundamentada",
    "ResultadoRecuperacao",
    "SnapshotElegibilidade",
    "SnapshotEvidenciaRecuperacao",
    "SolicitacaoConsultaVetorial",
    "SolicitacaoEmbedding",
    "TrechoVetorial",
    "adaptar_resultado_ferramenta_recuperacao",
    "adaptar_snapshot_evidencia",
    "adaptar_trechos_vetoriais",
    "avaliar_elegibilidade",
    "construir_resposta_fundamentada",
    "promover_trechos_com_proveniencia",
    "selecionar_evidencias",
]
