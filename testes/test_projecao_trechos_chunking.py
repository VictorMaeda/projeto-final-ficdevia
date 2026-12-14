from sqlalchemy.orm import Session

from backend.banco.conexao import Base
from engenharia_dados.banco.conexao_dados import criar_engine_dados
from engenharia_dados.banco.modelos_chunking import DocumentoChunk, DocumentoChunkSpan
from engenharia_dados.banco.projecao_trechos_chunking import projetar_spans_em_trechos
from engenharia_dados.identidade.elementos import calcular_element_content_hash


def _chunk(texto: str, *, unidade: str, inicio: int, fim: int) -> DocumentoChunk:
    span_texto = texto[inicio:fim] if unidade == "caracteres" else " ".join(texto.split()[inicio:fim])
    span = DocumentoChunkSpan(
        versao_documento_id=7,
        ordem_span=0,
        papel="conteudo",
        elemento_id=11,
        element_anchor="a" * 64,
        localizacao={"pagina": 2},
        offset_normalizado_inicio=inicio,
        offset_normalizado_fim=fim,
        unidade_offset=unidade,
        hash_conteudo_normalizado=calcular_element_content_hash(span_texto),
        parcial=True,
        offsets_mapeados=False,
    )
    chunk = DocumentoChunk(
        geracao_id=13,
        versao_documento_id=7,
        chunk_id="b" * 64,
        chunk_fingerprint="c" * 64,
        conteudo_indexavel=texto,
        conteudo_hash="d" * 64,
        config_hash="e" * 64,
        ordem_apresentacao=0,
        tipo_semantico="paragrafo",
        secao=None,
        metadados={},
        contrato_identidade="chunk-id-v3",
    )
    chunk.spans = [span]
    return chunk


def test_projeta_span_em_caracteres_e_associa_sem_flush() -> None:
    engine = criar_engine_dados("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    with Session(engine, autoflush=False) as sessao:
        chunk = _chunk("Ação — Cuiabá", unidade="caracteres", inicio=0, fim=5)
        resultado = projetar_spans_em_trechos(
            sessao,
            (chunk,),
            {11: "Ação — Cuiabá"},
            versoes_elementos={11: 7},
            versao_segmentacao="rf05-v1",
            referencias_origem={11: "pagina:2"},
        )
        assert resultado.trechos[0].conteudo == "Ação "
        assert resultado.associacoes[0].span is chunk.spans[0]
        assert resultado.associacoes[0].trecho is resultado.trechos[0]
        assert any(obj is chunk for obj in sessao.new)


def test_projeta_span_em_palavras_com_preservacao_do_intervalo() -> None:
    engine = criar_engine_dados("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    with Session(engine, autoflush=False) as sessao:
        chunk = _chunk("uma ação válida", unidade="palavras", inicio=1, fim=3)
        resultado = projetar_spans_em_trechos(
            sessao,
            (chunk,),
            {11: "uma ação válida"},
            versoes_elementos={11: 7},
            versao_segmentacao="rf05-v1",
            referencias_origem={11: "pagina:2"},
        )
        assert resultado.trechos[0].conteudo == "ação válida"


def test_falha_de_hash_nao_adiciona_objetos() -> None:
    engine = criar_engine_dados("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    with Session(engine, autoflush=False) as sessao:
        chunk = _chunk("texto", unidade="caracteres", inicio=0, fim=5)
        chunk.spans[0].hash_conteudo_normalizado = "f" * 64
        try:
            projetar_spans_em_trechos(
                sessao,
                (chunk,),
                {11: "texto"},
                versoes_elementos={11: 7},
                versao_segmentacao="rf05-v1",
                referencias_origem={11: "pagina:2"},
            )
        except ValueError as exc:
            assert "hash" in str(exc)
        else:
            raise AssertionError("projeção inválida deveria ser rejeitada")
        assert not sessao.new


def test_rejeita_versao_documental_incompativel_antes_de_adicionar() -> None:
    engine = criar_engine_dados("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    with Session(engine, autoflush=False) as sessao:
        chunk = _chunk("texto", unidade="caracteres", inicio=0, fim=5)
        try:
            projetar_spans_em_trechos(
                sessao,
                (chunk,),
                {11: "texto"},
                versoes_elementos={11: 99},
                versao_segmentacao="rf05-v1",
                referencias_origem={11: "pagina:2"},
            )
        except ValueError as exc:
            assert "versão documental" in str(exc)
        else:
            raise AssertionError("versão incompatível deveria ser rejeitada")
        assert not sessao.new
