# Consolidação de Entregáveis e Relatório Técnico — SEDUC-MT

Consolidação dos entregáveis exigidos na **Seção 11** de `documentos desafio/1 - projeto_final.pdf`.

---

## 1. Mapa de Entregáveis

| Entregável (Seção 11) | Localização no Repositório |
|---|---|
| Código-fonte e configurações sem segredos | `backend/`, `frontend/`, `engenharia_dados/`, `superset/`, `deploy/`, `.env.example` |
| README com instalação e execução | `README.md` |
| Dependências reproduzíveis | `pyproject.toml`, `uv.lock`, `superset/requirements.txt` |
| Ficha do contexto e regras de negócio | `docs/projeto/ficha-contexto-regras-negocio.md` |
| Dados fictícios e gabaritos | `engenharia_dados/catalogo/seed_demonstracao.py`, `testes/` |
| Esquemas de dados e migrations | `engenharia_dados/banco/migrations/` (`001` a `008`), `docs/banco/catalogo-schemas-tabelas-seduc.md`, `docs/banco/requisitos-e-tabelas-seduc.md`, `backend/esquemas/` |
| Acervo e instruções de indexação | `acervo docs seduc/`, `engenharia_dados/catalogo/`, `docs/arquitetura/guia-integracao-rf05.md`, `README.md` |
| Documentação da arquitetura e do agente (PEAS) | `docs/agente/agente-agno.md`, `docs/agente/guia-integracao-rf11.md`, `docs/arquitetura/decisoes-rf05-rf08-rf11.md` |
| Dashboard gerencial (Superset) | `superset/README.md`, `superset/assets/`, `superset/gestor-local/` |
| Matriz de testes e evidências | Seção 2 deste documento + suíte automatizada em `testes/` (`pytest`) + capturas em `docs/projeto/evidencias/` |
| Relatório técnico (limitações, custos e riscos) | Seção 3 deste documento |

---

## 2. Matriz de Rastreabilidade e Testes (RF01–RF12)

| Req. | Descrição | Principais Módulos | Cobertura de Testes (`testes/`) |
|---|---|---|---|
| **RF01** | Recepção de solicitações e protocolo | `backend/app.py`, `frontend/`, `backend/servicos/autenticacao.py` | `test_integracao_web_dados.py` |
| **RF02** | Entrada em múltiplos formatos | `engenharia_dados/extracao/validador_entrada.py`, `engenharia_dados/storage/silo_cliente.py` | `test_integracao_web_dados.py`, `test_configuracao_dados.py` |
| **RF03** | Extração, OCR, transcrição e validação | `engenharia_dados/extracao/extratores.py`, `estruturador_solicitacao.py`, `pii.py` | `test_integracao_web_dados.py`, `test_identidade_elementos.py` |
| **RF04** | Persistência relacional e isolamento | `backend/banco/`, `engenharia_dados/banco/`, migrations `001`–`008` | `test_persistencia_publica_postgres.py`, `test_integracao_web_dados.py` |
| **RF05** | Base de conhecimento, chunking, embeddings e RAG | `engenharia_dados/identidade/`, `engenharia_dados/recuperacao/`, `engenharia_dados/rag/`, `backend/agente/adaptador_rf05.py` | `test_chunking.py`, `test_recuperador_vetorial.py`, `test_resposta_fundamentada.py`, `test_integracao_rag_memoria.py`, `test_integracao_rf05_rf08_portal.py`, `test_migration_005_embeddings_hash.py` |
| **RF06** | Chatbot de atendimento fundamentado | `backend/agente/coordenador.py`, `backend/app.py`, `frontend/` | `test_agente_agno.py`, `test_integracao_rf05_rf08_portal.py` |
| **RF07** | Dashboard de indicadores (5 tabelas + 5 gráficos) | **Apache Superset** (`superset/assets/`, `superset/gestor-local/`) + views `public.vw_indicadores_base` | `superset/scripts/validate_assets.py`, `test_desempenho_consultas.py` |
| **RF08** | Minuta do relatório gerencial | `engenharia_dados/relatorios/`, `backend/servicos/relatorios_rf08.py` | `test_servico_minuta.py`, `test_servico_minuta_estruturada.py`, `test_provedor_openai_minuta.py`, `test_integracao_rf05_rf08_portal.py` |
| **RF09** | Encaminhamento e revisão humana | `backend/app.py`, `backend/servicos/estados.py`, `frontend/` | `test_integracao_web_dados.py`, `test_integracao_rf05_rf08_portal.py` |
| **RF10** | Dicionário de resposta e entrega controlada | `backend/esquemas/dicionario_resposta.py`, `backend/app.py` | `test_integracao_web_dados.py`, `test_integracao_contratos_completa.py` |
| **RF11** | Coordenação por agente (Agno + PEAS) | `backend/agente/`, `engenharia_dados/agentes/`, `docs/agente/agente-agno.md` | `test_agente_agno.py`, `test_contratos_coordenacao.py`, `test_ferramenta_recuperacao_vetorial.py` |
| **RF12** | Auditoria, limites e tratamento de falhas | `backend/esquemas/auditoria.py`, `backend/banco/modelos.py` (`execucoes_agente`) | `test_agente_agno.py`, `test_integracao_web_dados.py` |

A suíte contém cenários com resultados esperados para login e isolamento, anexos, processamento, atendimento individual, revisão gerencial e retomada. O seed fictício cria três protocolos de demonstração. Os testes são gabaritos automatizados, e a execução não substitui evidência visual da apresentação.

Os exemplos principais estão em `testes/test_integracao_web_dados.py` e `testes/test_seguranca_e_fluxos_portal.py`. Para executar a demonstração integrada, cadastre um pedido fictício, anexe um documento fictício, conclua o envio, revise e aprove a resposta como servidor e confirme a visualização pelo titular. Em seguida, gere um relatório, registre uma decisão e confira a versão. O cadastro de fontes exige banco, Silo e credenciais de indexação configurados.

**Registro das verificações:** a suíte automatizada (`pytest`) cobre os fluxos de entrada, extração multiformato, RAG, geração de minutas, revisão humana e segurança, e os painéis do Superset contam com validação estática em `superset/scripts/validate_assets.py`. A execução integrada com PostgreSQL, Silo, OpenAI e Superset depende da disponibilidade e configuração desses serviços no ambiente.

**Evidências visuais do ambiente em execução (`docs/projeto/evidencias/`):**
- **Abertura e entrada multiformato (`RF01`–`RF03`):** `01a-nova-solicitacao-formulario.png`, `01b-nova-solicitacao-anexo-audio.png`, `02a-acompanhamento-cidadao-audio-extraido.png`, `02b-acompanhamento-cidadao-bloqueio-revisao.png`
- **Extração, revisão humana e entrega controlada (`RF03`, `RF09`, `RF10`):** `03a-revisao-servidor-campos-e-verificacoes.png`, `03b-revisao-servidor-extracao-e-fontes.png`, `03c-revisao-servidor-minuta-e-decisao.png`, `03d-revisao-servidor-aprovada-toast.png`, `04a-resposta-oficial-cidadao-topo.png`, `04b-resposta-oficial-aprovada-e-avaliacao.png`
- **Chatbot RAG e localização de escolas (`RF05`, `RF06`, `RF11`, `SED07`):** `05-chatbot-rag-e-consulta-protocolo.png`, `06a-escolas-mapa-e-filtros.jpg`, `06b-escolas-lista-e-ideb.png`
- **Dashboard Superset e relatórios gerenciais (`RF07`–`RF09`):** `07a-indicadores-superset-topo.png`, `07b-indicadores-superset-graficos.png`, `08a-relatorios-lista-e-filtros.png`, `08b-relatorio-minuta-aprovada.png`, `08c-relatorio-indicadores-evolucao.png`, `08d-relatorio-indicadores-detalhes.png`
- **Acervo oficial e perfis de acesso (`RF05`, `RF12`):** `09-documentos-e-fontes-acervo.png`, `10-usuarios-gestao-perfis.png`

Para gerar evidência executável atualizada na máquina local:
```bash
uv run python testes/preparar_postgres.py
uv run pytest -q
```

---

## 3. Relatório Técnico — Limitações, Custos e Riscos

### Limitações conhecidas
- **Reprodução do banco:** a migration 001 pressupõe tabelas anteriores que não estão completas neste repositório. Em banco vazio a execução falha. A fixture RF05 é sintética e não comprova a instalação de produção.
- **Privacidade:** mensagens e motivos novos são mascarados por padrões conhecidos. Duas mensagens antigas detectadas no banco consultado foram mascaradas em 17/12/2026. O detector não cobre todas as formas de dados pessoais e os demais campos e cópias de segurança exigem avaliação.
- **Indicadores:** a comparação de tendência usa os dois últimos meses completos do recorte quando há série e contagens consistentes.
- **Dashboard (RF07):** os cinco gráficos principais estão configurados no Apache Superset (`Painel de atendimento SEDUC`: *Solicitações por mês*, *Solicitações por ano*, *Solicitações por serviço*, *Solicitações por situação atual* e *Tempo até a resolução*), e as cinco tabelas analíticas detalhadas (período/tempo, categorias, situações, pendências e decisões) são alimentadas pelas views `public.vw_indicadores_periodo`, `public.vw_indicadores_categorias`, `public.vw_indicadores_situacoes`, `public.vw_indicadores_pendencias` e `public.vw_indicadores_decisoes` — consolidadas a partir das tabelas `public.solicitacoes`, `public.pendencias`, `public.dicionarios_resposta`, `public.revisoes_humanas` e `public.entregas_respostas` via `public.vw_indicadores_base` — e exibidas na tela de relatórios gerenciais do portal.
- **Evidências:** os testes automatizados fornecem gabaritos programáticos; a execução completa dos fluxos externos (Silo, OpenAI e Superset) depende das credenciais e serviços configurados no ambiente.
- **Dependência de API externa para IA generativa:** embeddings e geração de texto exigem uma chave válida. Áudio e OCR de anexos do cidadão são processados localmente. O envio de texto livre à IA externa exige `PERMITIR_TEXTO_CIDADAO_IA_EXTERNA=true`.
- **Testes de concorrência real no PostgreSQL:** a suíte unitária usa SQLite/memória para rapidez; testes marcados com `@pytest.mark.integracao_docker` e `@pytest.mark.live_openai` exigem Docker ativo e chave OpenAI para validar `pgvector` e `FOR UPDATE` em PostgreSQL 16.
- **Escopo institucional:** respostas cobrem somente os documentos vigentes ingeridos no acervo (`SED01`–`SED10`); consultas fora do acervo ou sem evidência suficiente são encaminhadas para revisão humana.

### Estimativa de custos (protótipo / operação moderada)

Valores ilustrativos, sem medição de consumo ou cotação atualizada. Não representam custo contratado.
- **OpenAI API (`gpt-4o-mini` + `text-embedding-3-small` + `whisper-1`):**
  - Indexação inicial do acervo SEDUC (~30 documentos): < US\$ 0,05 em embeddings.
  - Atendimento/chat + geração de minutas (~1.000 interações/mês): ~US\$ 1 a US\$ 5/mês.
- **Infraestrutura (opcional em nuvem — GCP Compute Engine):**
  - Desenvolvimento local: **US\$ 0** (Docker Desktop + PostgreSQL 16 + Silo + Superset local).
  - VM de demonstração (Core + Superset + Caddy HTTPS): ~US\$ 25 a US\$ 50/mês conforme perfil da VM.

### Riscos e mitigações
| Risco | Impacto | Mitigação implementada |
|---|---|---|
| Alucinação de números em relatórios ou respostas | Alto | Indicadores calculados exclusivamente em SQL/código; prompt restritivo + verificação de números na minuta + revisão humana obrigatória (RF08/RF09/RF10). |
| Vazamento de dados pessoais (PII) a LLMs externos | Alto | Mascaramento/minimização de PII (`engenharia_dados/extracao/pii.py`) e uso exclusivo de dados fictícios em testes/demo. |
| Prompt injection em anexos enviados por cidadãos | Médio | Documentos tratados como conteúdo não confiável; transições de estado, permissões e liberação de respostas controladas exclusivamente pelo backend (não pelo LLM). |
| Exposição acidental de credenciais no repositório | Alto | `.env` listado no `.gitignore`; modelos sem segredos em `.env.example` e `deploy/gcp/superset.env.example`. |
| Uso de documento revogado nas respostas | Médio | Metadados de versão, vigência e política de elegibilidade (`engenharia_dados/recuperacao/politica_elegibilidade.py`) filtram fontes excluídas/revogadas. |
