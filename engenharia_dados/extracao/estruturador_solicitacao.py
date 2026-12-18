# Servico de processamento documental de solicitacoes: RF02 + RF03 + RF10 (estruturacao/persistencia) + RF12
import time
from typing import Any
from uuid import uuid4

from openai import OpenAIError
from pydantic import ValidationError
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from backend.banco.metadados import tabela_existe

from backend.banco.modelos import (
    Anexo,
    DicionarioRespostaTabela,
    ExtracaoDocumento,
    Pendencia,
    Solicitacao,
)
from backend.banco.repositorios import RepositorioAuditoria, RepositorioDicionario
from backend.dominio.seduc.servicos import CodigoServico
from backend.esquemas.auditoria import NovoEventoAuditoria, StatusEtapa
from backend.esquemas.dicionario_resposta import VERSAO_ESQUEMA_RESPOSTA, DicionarioResposta
from backend.esquemas.solicitacao import SituacaoSolicitacao
from backend.servicos.estados import mudar_estado
from engenharia_dados.banco.repositorios_dados import RepositorioPipelineAuditoria
from engenharia_dados.configuracao_dados import ConfiguracaoDados, carregar_configuracao_dados
from engenharia_dados.extracao.campos_solicitacao import extrair_campos
from engenharia_dados.extracao.extratores import extrair_conteudo_multiformato
from engenharia_dados.extracao.openai_adaptador import AdaptadorOpenAI
from engenharia_dados.extracao.pii import mascarar_pii
from engenharia_dados.extracao.validador_entrada import (
    ErroValidacaoEntrada,
    validar_entrada_multiformato,
)
from engenharia_dados.storage.silo_cliente import ProtocoloStorage

# Campos minimos esperados por servico SEDUC para verificacao de pendencias (RF03 / RF10)
CAMPOS_OBRIGATORIOS_POR_SERVICO: dict[CodigoServico, tuple[str, ...]] = {
    CodigoServico.SED01: ("municipio", "etapa_ensino"),
    CodigoServico.SED02: ("municipio", "escola_citada"),
    CodigoServico.SED03: ("municipio", "escola_citada"),
    CodigoServico.SED08: ("municipio",),
    CodigoServico.SED10: ("etapa_ensino", "documentos_mencionados"),
}


_ROTULOS_CAMPOS_OBRIGATORIOS = {
    "municipio": "Município",
    "etapa_ensino": "Etapa de ensino",
    "escola_citada": "Escola citada",
    "documentos_mencionados": "Documentos mencionados",
}


class ProcessadorSolicitacaoDados:
    """Processa anexos e texto da solicitacao, estrutura dados_extraidos e persiste DicionarioResposta (RF10)."""

    def __init__(
        self,
        sessao: Session,
        storage: ProtocoloStorage,
        *,
        config: ConfiguracaoDados | None = None,
    ) -> None:
        self.sessao = sessao
        self.storage = storage
        self.config = config or carregar_configuracao_dados()
        self.repo_auditoria = RepositorioAuditoria(sessao)
        self.repo_pipeline = RepositorioPipelineAuditoria(sessao)
        self.repo_dicionario = RepositorioDicionario(sessao)

    def registrar_anexo_idempotente(
        self,
        solicitacao: Solicitacao,
        nome_arquivo: str,
        conteudo: bytes,
        *,
        tipo_mime: str | None = None,
    ) -> tuple[Anexo, bool]:
        """Valida entrada (RF02), armazena no Silo sem duplicar por SHA-256 e registra Anexo."""
        meta = validar_entrada_multiformato(
            nome_arquivo,
            conteudo,
            tipo_mime_informado=tipo_mime,
            config=self.config,
        )

        existente = self.sessao.scalar(
            select(Anexo).where(
                Anexo.solicitacao_id == solicitacao.id,
                Anexo.sha256 == meta.sha256,
            )
        )
        if existente is not None:
            return existente, False

        chave_silo = f"{solicitacao.protocolo}/{meta.sha256}{meta.extensao}"
        armazenado = self.storage.enviar_se_ausente(
            self.config.bucket_anexos,
            chave_silo,
            conteudo,
            sha256_esperado=meta.sha256,
            content_type=meta.tipo_mime,
        )

        anexo = Anexo(
            solicitacao_id=solicitacao.id,
            nome_original=meta.nome_original,
            tipo_mime=meta.tipo_mime,
            formato=meta.formato_detectado,
            tamanho_bytes=meta.tamanho_bytes,
            sha256=meta.sha256,
            caminho_arquivo=armazenado.uri_s3,
            status_leitura="recebido",
        )
        self.sessao.add(anexo)
        self.sessao.flush()
        return anexo, True

    def processar_solicitacao(
        self,
        solicitacao: Solicitacao,
        *,
        usar_openai_estruturacao: bool = False,
        autor_id: str = "pipeline_dados",
        minuta_padrao: str | None = None,
        resultado_proposto: str | None = None,
        fontes_extras: list[dict[str, Any]] | None = None,
    ) -> DicionarioResposta | None:
        """Executa extracao, validacao, estruturacao RF10 e auditoria RF12 de forma idempotente."""
        inicio = time.monotonic()

        ja_existe_versao = self.sessao.scalar(
            select(DicionarioRespostaTabela).where(
                DicionarioRespostaTabela.solicitacao_id == solicitacao.id,
                DicionarioRespostaTabela.versao == solicitacao.versao_atual,
            )
        )
        precisa_nova_versao = False
        if ja_existe_versao is not None:
            dic_existente = DicionarioResposta.model_validate(ja_existe_versao.dados_json)
            if dic_existente.situacao != SituacaoSolicitacao.ERRO_PROCESSAMENTO:
                if (
                    SituacaoSolicitacao(solicitacao.situacao) == SituacaoSolicitacao.ERRO_PROCESSAMENTO
                    and dic_existente.situacao
                    in {SituacaoSolicitacao.AGUARDANDO_REVISAO, SituacaoSolicitacao.AGUARDANDO_COMPLEMENTACAO}
                ):
                    mudar_estado(
                        self.sessao,
                        solicitacao,
                        SituacaoSolicitacao.EM_PROCESSAMENTO,
                        motivo="Retomada do processamento a partir de versão já estruturada",
                        autor_id=autor_id,
                    )
                    mudar_estado(
                        self.sessao,
                        solicitacao,
                        dic_existente.situacao,
                        motivo="Dicionário estruturado preservado na retomada",
                        autor_id=autor_id,
                    )
                if SituacaoSolicitacao(solicitacao.situacao) in (
                    SituacaoSolicitacao.RECEBIDA,
                    SituacaoSolicitacao.EM_PROCESSAMENTO,
                    SituacaoSolicitacao.AGUARDANDO_REVISAO,
                ):
                    return dic_existente
            else:
                precisa_nova_versao = True

        if SituacaoSolicitacao(solicitacao.situacao) in (
            SituacaoSolicitacao.RECEBIDA,
            SituacaoSolicitacao.AGUARDANDO_COMPLEMENTACAO,
            SituacaoSolicitacao.EM_CORRECAO,
            SituacaoSolicitacao.ERRO_PROCESSAMENTO,
            SituacaoSolicitacao.REPROVADA,
            SituacaoSolicitacao.RESPONDIDA,
        ):
            mudar_estado(
                self.sessao,
                solicitacao,
                SituacaoSolicitacao.EM_PROCESSAMENTO,
                motivo="Inicio do processamento de dados e extracao documental",
                autor_id=autor_id,
            )

        if precisa_nova_versao:
            # Preserva a versão legada com erro e abre a nova versão já em em_processamento.
            solicitacao.versao_atual += 1

        ja_existe_versao = self.sessao.scalar(
            select(DicionarioRespostaTabela).where(
                DicionarioRespostaTabela.solicitacao_id == solicitacao.id,
                DicionarioRespostaTabela.versao == solicitacao.versao_atual,
            )
        )
        if ja_existe_versao is not None:
            dic_existente = DicionarioResposta.model_validate(ja_existe_versao.dados_json)
            if dic_existente.situacao in {
                SituacaoSolicitacao.AGUARDANDO_REVISAO,
                SituacaoSolicitacao.AGUARDANDO_COMPLEMENTACAO,
            }:
                if SituacaoSolicitacao(solicitacao.situacao) == SituacaoSolicitacao.EM_PROCESSAMENTO:
                    mudar_estado(
                        self.sessao,
                        solicitacao,
                        dic_existente.situacao,
                        motivo="Dicionário estruturado preservado na retomada",
                        autor_id=autor_id,
                    )
                return dic_existente

        batch_id = f"sol-{solicitacao.protocolo}-v{solicitacao.versao_atual}-{uuid4().hex[:6]}"

        dados_anexos: list[dict[str, Any]] = []
        fontes_rastreadas: list[dict[str, Any]] = []
        pendencias: list[str] = []
        verificacoes: list[dict[str, Any]] = []
        observacoes_internas: list[str] = []
        erros_leitura = 0
        textos_para_estruturar: list[str] = []
        evidencias_campos: list[dict[str, Any]] = []

        if solicitacao.texto_solicitacao:
            info_pii = mascarar_pii(solicitacao.texto_solicitacao)
            textos_para_estruturar.append(info_pii.texto_mascarado)
            evidencias_campos.append({"arquivo": "texto_solicitacao", "texto": info_pii.texto_mascarado})
            fontes_rastreadas.append(
                {
                    "origem": "texto_solicitacao",
                    "protocolo": solicitacao.protocolo,
                    "pii_mascarado": info_pii.pii_detectado,
                }
            )

        for anexo in solicitacao.anexos:
            try:
                _, _, resto = anexo.caminho_arquivo.partition("://")
                bucket, _, chave = resto.partition("/")
                conteudo = self.storage.ler_bytes(bucket, chave)
                resultado = extrair_conteudo_multiformato(
                    anexo.nome_original,
                    conteudo,
                    anexo.formato,
                    mascarar_pii_nos_elementos=True,
                    midia_sensivel=True,
                    config=self.config,
                )
                anexo.status_leitura = "extraido"
                anexo.erro_leitura = None

                metodo_tabela = {
                    "pdf_textual": "texto",
                    "pdf_digitalizado": "ocr",
                    "audio": "transcricao",
                    "docx": "docx",
                    "xlsx": "xlsx",
                    "csv": "csv",
                    "json": "json",
                    "texto": "texto",
                }.get(resultado.formato, "texto")
                if "ocr" in resultado.metodo_extracao.lower():
                    metodo_tabela = "ocr"

                for el in resultado.elementos[:50]:
                    evidencia = {
                        "arquivo": anexo.nome_original, "pagina": el.pagina,
                        "linha": el.linha_inicio, "ordem": el.ordem, "texto": el.conteudo_texto,
                    }
                    if el.tipo_elemento == "registro_tabular" and isinstance(el.dados_tabela_json, dict):
                        evidencia["registro"] = el.dados_tabela_json
                        if resultado.formato == "xlsx":
                            evidencia["aba"] = el.secao_hierarquia
                    evidencias_campos.append(evidencia)
                    ref = f"{anexo.nome_original}"
                    if el.pagina:
                        ref += f" · pág. {el.pagina}"
                    if el.linha_inicio:
                        ref += f" · linha {el.linha_inicio}"
                    self.sessao.add(
                        ExtracaoDocumento(
                            anexo_id=anexo.id,
                            versao=solicitacao.versao_atual,
                            metodo=metodo_tabela,
                            pagina=el.pagina if el.pagina and el.pagina > 0 else None,
                            linha=el.linha_inicio if el.linha_inicio and el.linha_inicio > 0 else None,
                            aba=el.secao_hierarquia if resultado.formato == "xlsx" else None,
                            referencia_origem=ref,
                            texto_extraido=el.conteudo_texto,
                            dados_estruturados={"ordem": el.ordem, "secao": el.secao_hierarquia},
                            inconsistencias=list(resultado.avisos),
                            versao_esquema=VERSAO_ESQUEMA_RESPOSTA,
                            ferramenta=resultado.metodo_extracao,
                            modelo=resultado.modelo_utilizado,
                        )
                    )

                if resultado.texto_consolidado:
                    textos_para_estruturar.append(resultado.texto_consolidado)
                if resultado.pii_detectado:
                    observacoes_internas.append(
                        f"PII detectado e mascarado em '{anexo.nome_original}': {', '.join(resultado.tipos_pii)}"
                    )
                for aviso in resultado.avisos:
                    pendencias.append(f"{anexo.nome_original}: {aviso}")

                dados_anexos.append(
                    {
                        "anexo_id": anexo.id,
                        "arquivo": anexo.nome_original,
                        "formato": resultado.formato,
                        "metodo_extracao": resultado.metodo_extracao,
                        "sha256": anexo.sha256,
                        "total_elementos": len(resultado.elementos),
                        "total_tabelas": len(resultado.tabelas),
                        "trechos_origem": [
                            {
                                "ordem": el.ordem,
                                "pagina": el.pagina,
                                "linha_inicio": el.linha_inicio,
                                "secao": el.secao_hierarquia,
                                "trecho": el.conteudo_texto[:300],
                            }
                            for el in resultado.elementos[:20]
                        ],
                        "tabelas": resultado.tabelas[:5],
                    }
                )
                fontes_rastreadas.append(
                    {
                        "origem": "anexo",
                        "arquivo": anexo.nome_original,
                        "sha256": anexo.sha256,
                        "caminho_silo": anexo.caminho_arquivo,
                        "paginas_ou_linhas": len(resultado.elementos),
                    }
                )
                verificacoes.append(
                    {
                        "regra": "extracao_anexo_rf02_rf03",
                        "arquivo": anexo.nome_original,
                        "status": "aprovada",
                    }
                )
            except (ErroValidacaoEntrada, ValueError, Exception) as exc:
                erros_leitura += 1
                anexo.status_leitura = "erro"
                anexo.erro_leitura = "Não foi possível processar este arquivo."
                pendencias.append(f"Falha ao ler anexo '{anexo.nome_original}'. Confira o formato e reenvie o arquivo.")
                verificacoes.append(
                    {
                        "regra": "extracao_anexo_rf02_rf03",
                        "arquivo": anexo.nome_original,
                        "status": "falha",
                        "detalhe": str(exc),
                    }
                )
                if tabela_existe(self.sessao, "auditoria", "dlq_registros"):
                    self.repo_pipeline.enviar_para_dlq(
                        batch_id=batch_id,
                        protocolo=solicitacao.protocolo,
                        fonte="solicitacao_anexo",
                        caminho_bruto=anexo.caminho_arquivo,
                        sha256=anexo.sha256,
                        formato=anexo.formato,
                        etapa_falha="extracao_multiformato",
                        tipo_erro=type(exc).__name__,
                        mensagem_erro=str(exc),
                    )

        campos_estruturados: dict[str, Any] = {}
        modelo_usado: str | None = None
        versao_prompt: str | None = None

        if usar_openai_estruturacao and textos_para_estruturar:
            adaptador = AdaptadorOpenAI(self.config)
            if adaptador.disponivel:
                try:
                    resp = adaptador.extrair_campos_solicitacao(
                        "\n\n".join(textos_para_estruturar),
                        categoria_sugerida=solicitacao.categoria,
                    )
                    campos_estruturados = dict(resp.conteudo)
                    modelo_usado = resp.modelo
                    versao_prompt = resp.versao_prompt
                except (OpenAIError, ValidationError) as exc:
                    observacoes_internas.append(
                        f"Estruturação por IA indisponível ({type(exc).__name__}). "
                        "Dados processados sem IA e sujeitos à revisão humana."
                    )

        campos_estruturados, verificacoes_campos, conflitos = extrair_campos(
            evidencias_campos, campos_estruturados,
        )
        verificacoes.extend(verificacoes_campos)
        pendencias.extend(conflitos)
        if (campos_estruturados.get("servico_identificado")
                and campos_estruturados["servico_identificado"] != solicitacao.categoria):
            pendencias.append("A classificação sugerida difere do serviço selecionado. Confira na revisão humana.")

        categoria = CodigoServico(solicitacao.categoria)
        if categoria != CodigoServico.OUTROS and not solicitacao.servico_codigo:
            if tabela_existe(self.sessao, "analytics_gold", "dim_servico_seduc"):
                bind = self.sessao.get_bind()
                schema = bind.get_execution_options().get("schema_translate_map", {}).get(
                    "analytics_gold", "analytics_gold"
                )
                tabela_srv = "analytics_gold.dim_servico_seduc" if schema else "dim_servico_seduc"
                existe_srv = self.sessao.execute(
                    text(f"SELECT 1 FROM {tabela_srv} WHERE codigo = :codigo"),
                    {"codigo": categoria.value},
                ).scalar()
                if existe_srv:
                    solicitacao.servico_codigo = categoria.value
        campos_formulario = dict(solicitacao.dados_formulario or {})
        campos_exigidos = CAMPOS_OBRIGATORIOS_POR_SERVICO.get(categoria, ())
        campos_ausentes = False
        for campo in campos_exigidos:
            tem_no_formulario = bool(
                campos_formulario.get(campo)
                or (campo == "etapa_ensino" and campos_formulario.get("etapa"))
                or (campo == "escola_citada" and (campos_formulario.get("escola") or campos_formulario.get("escola_origem")))
            )
            if not campos_estruturados.get(campo) and not tem_no_formulario:
                rotulo = _ROTULOS_CAMPOS_OBRIGATORIOS[campo]
                pendencias.append(f"Campo obrigatório ausente no serviço {categoria.value}: “{rotulo}”.")
                campos_ausentes = True

        pendencias_existentes = set(
            self.sessao.scalars(
                select(Pendencia.descricao).where(
                    Pendencia.solicitacao_id == solicitacao.id,
                    Pendencia.resolvida_em.is_(None),
                )
            ).all()
        )
        for desc_pend in pendencias:
            if desc_pend not in pendencias_existentes:
                self.sessao.add(
                    Pendencia(
                        solicitacao_id=solicitacao.id,
                        descricao=desc_pend,
                    )
                )
                pendencias_existentes.add(desc_pend)

        if erros_leitura > 0 and not dados_anexos and not solicitacao.texto_solicitacao:
            mudar_estado(
                self.sessao,
                solicitacao,
                SituacaoSolicitacao.ERRO_PROCESSAMENTO,
                motivo="Todos os anexos falharam na leitura",
                autor_id=autor_id,
            )
            duracao_ms = int((time.monotonic() - inicio) * 1000)
            self.repo_auditoria.registrar_evento(
                NovoEventoAuditoria(
                    protocolo=solicitacao.protocolo,
                    etapa="extracao_e_estruturacao_dados",
                    status=StatusEtapa.FALHA,
                    ferramenta="processador_solicitacao_dados",
                    duracao_ms=duracao_ms,
                    erro="Falha integral na leitura de anexos",
                    autor_id=autor_id,
                )
            )
            return None

        situacao_destino = (
            SituacaoSolicitacao.AGUARDANDO_COMPLEMENTACAO
            if (erros_leitura > 0 or campos_ausentes or (not solicitacao.texto_solicitacao and not dados_anexos))
            else SituacaoSolicitacao.AGUARDANDO_REVISAO
        )

        mudar_estado(
            self.sessao,
            solicitacao,
            situacao_destino,
            motivo="Dados estruturados e salvos. Aguardando revisão ou complementação.",
            autor_id=autor_id,
        )

        if fontes_extras:
            fontes_rastreadas.extend(fontes_extras)

        dicionario = DicionarioResposta(
            protocolo=solicitacao.protocolo,
            categoria=categoria,
            dados_extraidos={
                "texto_mascarado": mascarar_pii(solicitacao.texto_solicitacao or "").texto_mascarado
                or None,
                "campos_formulario": campos_formulario,
                "campos_estruturados": campos_estruturados,
                "anexos": dados_anexos,
            },
            verificacoes=verificacoes,
            fontes=fontes_rastreadas,
            pendencias=pendencias,
            resultado_proposto=resultado_proposto,
            minuta_resposta=minuta_padrao,
            versao=solicitacao.versao_atual,
            situacao=situacao_destino,
            revisao=None,
            observacoes_internas=observacoes_internas,
        )

        self.repo_dicionario.salvar_versao(solicitacao, dicionario)
        duracao_ms = int((time.monotonic() - inicio) * 1000)
        self.repo_auditoria.registrar_evento(
            NovoEventoAuditoria(
                protocolo=solicitacao.protocolo,
                etapa="extracao_e_estruturacao_dados",
                status=StatusEtapa.CONCLUIDA,
                ferramenta="processador_solicitacao_dados",
                fontes=[f.get("arquivo", f.get("origem", "")) for f in fontes_rastreadas],
                modelo=modelo_usado,
                versao_prompt=versao_prompt,
                duracao_ms=duracao_ms,
                autor_id=autor_id,
                detalhes={
                    "versao_dicionario": dicionario.versao,
                    "situacao_destino": situacao_destino.value,
                    "erros_leitura": erros_leitura,
                },
            )
        )
        return dicionario
