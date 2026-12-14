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
from .contratos_embeddings import (
    EmbeddingTrecho,
    ErroContratoEmbedding,
    ProvedorEmbeddings,
    RespostaEmbeddings,
    SolicitacaoEmbedding,
    SolicitacaoEmbeddingTrecho,
)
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
from .ponte_consulta_textual import PonteConsultaTextual
from .provedor_embeddings import ProvedorOpenAIEmbeddings
from .recuperador_vetorial import RecuperadorVetorialMemoria
from .repositorio_embeddings import (
    EmbeddingConflitante,
    EmbeddingLegadoNaoVerificado,
    ErroPersistenciaEmbedding,
    HashEmbeddingIncompativel,
    ModeloEmbeddingNaoEncontrado,
    ProvenienciaTrecho,
    RepositorioEmbeddings,
    ResultadoPersistenciaEmbedding,
    ResultadoPersistenciaEmbeddings,
    TrechoEmbeddingNaoEncontrado,
)
from .resposta_fundamentada import RespostaFundamentada, construir_resposta_fundamentada
from .selecao import selecionar_evidencias
from .servico_embeddings import EmbeddingChunk, gerar_embeddings_chunks, gerar_embeddings_trechos

__all__ = [
    "AdaptadorConsultaVetorial",
    "AdaptadorEmbeddings",
    "CandidataRevisao",
    "CandidatoInelegivel",
    "CitacaoRecuperada",
    "DecisaoElegibilidade",
    "EmbeddingChunk",
    "EmbeddingConflitante",
    "EmbeddingLegadoNaoVerificado",
    "EmbeddingTrecho",
    "EntradaRecuperacao",
    "ErroContratoEmbedding",
    "ErroPersistenciaEmbedding",
    "EstadoRecuperacao",
    "EvidenciaRecuperada",
    "ExecutorRecuperacaoPostgreSQL",
    "HashEmbeddingIncompativel",
    "ModeloEmbeddingNaoEncontrado",
    "MotivoElegibilidade",
    "MotivoRevisao",
    "PonteConsultaTextual",
    "ProvedorEmbeddings",
    "ProvedorOpenAIEmbeddings",
    "ProvenienciaTrecho",
    "Recuperador",
    "RecuperadorVetorialMemoria",
    "RepositorioEmbeddings",
    "RespostaEmbeddings",
    "RespostaFundamentada",
    "ResultadoPersistenciaEmbedding",
    "ResultadoPersistenciaEmbeddings",
    "ResultadoRecuperacao",
    "SnapshotElegibilidade",
    "SnapshotEvidenciaRecuperacao",
    "SolicitacaoConsultaVetorial",
    "SolicitacaoEmbedding",
    "SolicitacaoEmbeddingTrecho",
    "TrechoEmbeddingNaoEncontrado",
    "TrechoVetorial",
    "adaptar_resultado_ferramenta_recuperacao",
    "adaptar_snapshot_evidencia",
    "adaptar_trechos_vetoriais",
    "avaliar_elegibilidade",
    "construir_resposta_fundamentada",
    "gerar_embeddings_chunks",
    "gerar_embeddings_trechos",
    "promover_trechos_com_proveniencia",
    "selecionar_evidencias",
]
