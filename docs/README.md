# Documentação — SEDUC Atende (SEDUC-MT)

Índice central da documentação técnica, arquitetural e de entregáveis do projeto.

---

## 1. Projeto e Entregáveis (`docs/projeto/`)
- [Ficha de Contexto e Regras de Negócio (Seção 3)](projeto/ficha-contexto-regras-negocio.md) — delimitação `SED01–SED10`, regras de negócio, perfis, indicadores (Superset) e contrato de resposta.
- [Consolidação de Entregáveis e Relatório Técnico (Seção 11)](projeto/relatorio-tecnico-entregaveis.md) — mapa de entregáveis, matriz de rastreabilidade/testes (`RF01–RF12`), limitações, custos e riscos.

## 2. Agente Inteligente e Guardrails (`docs/agente/`)
- [Agente Agno, Quadro PEAS e Política de Guardrails](agente/agente-agno.md) — arquitetura do `CoordenadorAgno`, ferramentas, RBAC, trava `fora_de_escopo` e auditoria.
- [Guia de Integração RF11](agente/guia-integracao-rf11.md) — contratos e fronteiras de coordenação do agente.

## 3. Arquitetura, RAG, Relatórios e Web (`docs/arquitetura/`)
- [Decisões Arquiteturais (RF05 / RF08 / RF11)](arquitetura/decisoes-rf05-rf08-rf11.md)
- [Guia de Integração RF05 (RAG e Recuperação Vetorial)](arquitetura/guia-integracao-rf05.md)
- [Guia de Integração RF08 (Minutas Gerenciais)](arquitetura/guia-integracao-rf08.md)
- [Histórico Técnico RF05 (Normalização, Chunking e Pipeline Local)](arquitetura/historico-rf05.md)
- [Desempenho e Otimizações Web](arquitetura/desempenho-web.md)

## 4. Banco de Dados (`docs/banco/`)
- [Catálogo de Schemas e Tabelas SEDUC](banco/catalogo-schemas-tabelas-seduc.md)
- [Requisitos e Tabelas SEDUC](banco/requisitos-e-tabelas-seduc.md)

## 5. Painel Gerencial e Infraestrutura (fora de `docs/`)
- [Apache Superset — Painel Gerencial (RF07)](../superset/README.md)
- [Deploy GCP / Compute Engine](../deploy/gcp/README.md)
- [Guia de Instalação e Execução Local](../README.md)
