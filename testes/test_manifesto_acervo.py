import hashlib
import json
from pathlib import Path

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from engenharia_dados.banco.conexao_dados import criar_engine_dados, criar_tabelas_dados
from engenharia_dados.banco.modelos_dados import DocumentoVersao, FonteAcervo
from engenharia_dados.catalogo.sincronizar_manifesto import (
    _resolver_metadados_item,
    sincronizar_acervo_local,
)
from engenharia_dados.configuracao_dados import ConfiguracaoDados
from engenharia_dados.storage.silo_cliente import ClienteStorageLocal


def test_manifesto_versionado_confere_hashes_e_cobre_todos_os_originais():
    raiz = Path(__file__).resolve().parents[1] / "acervo docs seduc"
    manifesto = json.loads((raiz / "MANIFEST.json").read_text())
    arquivos = set()
    hashes = set()
    for item in manifesto:
        _, meta = _resolver_metadados_item(item, 1)
        assert meta["codigo"]
        assert item["sha256"] not in hashes
        hashes.add(item["sha256"])
        for nome in [item["arquivo"], *item.get("arquivos_equivalentes", [])]:
            assert hashlib.sha256((raiz / nome).read_bytes()).hexdigest() == item["sha256"]
            arquivos.add(nome)
    assert arquivos == {
        p.relative_to(raiz).as_posix()
        for p in raiz.rglob("*")
        if p.suffix.lower() in {".pdf", ".xlsx"}
    }


def test_fonte_desconhecida_nao_recebe_autorizacao_implicita():
    with pytest.raises(ValueError, match="Metadados explícitos"):
        _resolver_metadados_item({"arquivo": "novo.pdf"}, 10)


def test_importacao_local_e_idempotente_e_respeita_revogacao(tmp_path):
    raiz = tmp_path / "acervo"
    raiz.mkdir()
    conteudo = b'{"orientacao":"Consulte a escola"}'
    (raiz / "orientacao.json").write_bytes(conteudo)
    item = {
        "arquivo": "orientacao.json",
        "sha256": hashlib.sha256(conteudo).hexdigest(),
        "url": "https://exemplo.local/documento",
        "metadados": {
            "codigo": "TESTE",
            "titulo": "Documento fictício",
            "orgao": "SEDUC-MT",
            "tipo": "Orientação",
            "status_vigencia": "vigente",
            "autorizado": True,
            "confiavel": True,
            "servicos": ["SED01"],
            "finalidade": "Teste fictício",
        },
    }
    manifesto = raiz / "MANIFEST.json"
    manifesto.write_text(json.dumps([item]))
    engine = criar_engine_dados("sqlite:///:memory:")
    criar_tabelas_dados(engine)
    storage = ClienteStorageLocal(tmp_path / "silo")
    cfg = ConfiguracaoDados(OPENAI_API_KEY=None)
    with Session(engine) as sessao:
        resultado = sincronizar_acervo_local(sessao, storage, raiz, config=cfg)
        sessao.commit()
        assert resultado.novas_versoes == 1
        v = sessao.scalar(select(DocumentoVersao))
        assert v.vigente and not v.nao_confiavel
        nova_versao = b'{"orientacao":"Orientacao atualizada da escola"}'
        (raiz / "orientacao2.json").write_bytes(nova_versao)
        item2 = {
            **item,
            "arquivo": "orientacao2.json",
            "sha256": hashlib.sha256(nova_versao).hexdigest(),
        }
        manifesto.write_text(json.dumps([item, item2]))
        for _ in range(2):
            sincronizar_acervo_local(sessao, storage, raiz, config=cfg)
            sessao.commit()
        sessao.expire_all()
        assert sessao.scalar(select(func.count(DocumentoVersao.id))) == 2
        assert (
            sessao.scalar(select(func.count(DocumentoVersao.id)).where(DocumentoVersao.vigente))
            == 1
        )
        item["metadados"].update(autorizado=False, status_vigencia="revogado")
        manifesto.write_text(json.dumps([item, item2]))
        resultado = sincronizar_acervo_local(sessao, storage, raiz, config=cfg)
        sessao.commit()
        assert resultado.duplicadas_ignoradas == 2
        sessao.expire_all()
        assert sessao.scalar(select(func.count(DocumentoVersao.id))) == 2
        assert not sessao.scalar(select(FonteAcervo)).autorizado
        assert not sessao.scalar(select(DocumentoVersao)).vigente
