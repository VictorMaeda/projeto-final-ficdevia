# Ficha de Contexto e Regras de Negócio — SEDUC-MT

Documento elaborado conforme a **Seção 3 (Definição do contexto de aplicação)** de `documentos desafio/1 - projeto_final.pdf` e a situação-problema `documentos desafio/SEDUC_situacao_problema.pdf`.

---

## 1. Ficha de Caracterização do Domínio

| Elemento | Definição da Equipe |
|---|---|
| **Secretaria / órgão** | Secretaria de Estado de Educação de Mato Grosso (**SEDUC-MT**) — Núcleo de Atendimento ao Cidadão, Matrícula e Documentação Escolar. |
| **Situação-problema** | A SEDUC-MT recebe demandas variadas de estudantes, responsáveis legais e servidores em múltiplos formatos (texto, PDFs textuais/digitalizados, DOCX, planilhas e áudio). O atendimento manual dificulta a padronização, a conferência documental e a rastreabilidade. A plataforma aplica extração multiformato, RAG sobre acervo institucional oficial, painel analítico (Apache Superset), minutas gerenciais e revisão humana obrigatória antes de qualquer resposta oficial. |
| **Delimitação de escopo** | Embora o texto genérico do enunciado mencione *"serviços previdenciários"* por herança de modelo, o catálogo oficial atribuído à SEDUC-MT (`SED01` a `SED10`) é **exclusivamente educacional**. Este protótipo delimita sua competência aos serviços `SED01`–`SED10`, encaminhando demandas fora do escopo (`OUTROS`) para triagem/revisão humana. |
| **Serviços atendidos** | `SED01` Matrícula escolar; `SED02` Transferência escolar; `SED03` Renovação de matrícula; `SED04` Histórico escolar; `SED05` Certificado de conclusão; `SED06` Declaração escolar; `SED07` Localização de escolas; `SED08` Educação de Jovens e Adultos (EJA); `SED09` Educação Especial; `SED10` Documentação para matrícula. |
| **Dados e documentos** | **Entradas aceitas (RF02):** texto digitado, áudio, PDF textual/digitalizado (OCR), DOCX, JSON, XLSX e CSV (limite configurável em `EXTRACTION_MAX_FILE_MB=50`). **Campos obrigatórios:** solicitante autenticado, categoria (`SED01`–`SED10`), descrição da demanda e anexos pertinentes. **Acervo oficial:** portarias, resoluções normativas, manuais de matrícula, Carta de Serviços da SEDUC-MT, diretrizes da EJA, normas de Educação Especial e relação oficial de escolas estaduais (`acervo docs seduc/` + `engenharia_dados/catalogo/acervo_seduc_web.py`). Todos os dados pessoais usados em demonstração/testes são fictícios. |
| **Regras de negócio** | 1) Toda solicitação recebe protocolo único e segue a máquina de estados controlada por código (`Recebida → Em processamento → Aguardando revisão → Aprovada → Respondida`, além de `Aguardando complementação`, `Reprovada`, `Em correção` e `Erro de processamento`).<br>2) Nenhuma decisão administrativa ou minuta é entregue ao cidadão sem **aprovação humana** registrada (identidade do revisor, data, justificativa e versão).<br>3) Aprovação do relatório gerencial (RF08/RF09) **não** aprova solicitações individuais.<br>4) Na ausência de evidência documental no acervo ou em conflito normativo não resolvido, o agente/RAG encaminha para revisão humana sem inventar dados.<br>5) Alterações após aprovação exigem nova revisão e versionamento.<br>6) Documentos são tratados como conteúdo não confiável (proteção contra prompt injection e mascaramento de PII antes de envio a modelos externos). |
| **Responsável humano** | Perfis **`servidor`** (analista/revisor da SEDUC-MT) e **`admin`** (gestão de contas e supervisão). Apenas `servidor` e `admin` acessam a fila de revisão individual, o painel de indicadores (Apache Superset) e a aprovação de minutas gerenciais. |
| **Indicadores específicos (RF07 — Apache Superset)** | Painel gerencial oficial em **Apache Superset** (`superset/`), alimentado por consultas SQL em `public.vw_indicadores_base` e `public.historico_estados`, com filtros por período, categoria (`SED01`–`SED10`) e situação:<br>- **Volume total de solicitações:** `COUNT(DISTINCT protocolo)` (exclui duplicidades).<br>- **Distribuição por categoria e situação:** `COUNT(*) / total_periodo`.<br>- **Taxa de aprovação / reprovação:** `aprovadas / (aprovadas + reprovadas)` (denominador explícito: apenas decisões concluídas).<br>- **Pendências ativas:** solicitações em `aguardando_revisao`, `aguardando_complementacao` ou `em_correcao`.<br>- **Tempo médio de processamento/resolução:** média de `EXTRACT(EPOCH FROM (data_aprovacao - data_criacao))` ignorando registros sem data final (dados ausentes explicitados).<br>- **Indicadores de domínio SEDUC:** concentração por serviço (`SED01`–`SED10`), unidades/DREs e cobertura documental. |
| **Resposta esperada** | **Dicionário de resposta (RF10):** estrutura JSON versionada (`backend/esquemas/dicionario_resposta.py`) contendo `protocolo`, `categoria`, `dados_extraidos`, `verificacoes`, `fontes`, `pendencias`, `resultado_proposto`, `minuta_resposta`, `versao`, `situacao` e `revisao`.<br>**Canal de entrega:** disponibilização no portal web autenticado na área de acompanhamento do cidadão **somente** após transição para `Aprovada`/`Respondida`, exibindo apenas os campos públicos autorizados. |

---

## 2. Separação entre Componentes Comuns e Domínio SEDUC-MT

Conforme recomendado na Seção 3 do enunciado, os elementos específicos da SEDUC-MT permanecem isolados dos componentes reutilizáveis:

- **Domínio SEDUC:** `backend/dominio/seduc/servicos.py`, `backend/domain.py`, `engenharia_dados/catalogo/` e `acervo docs seduc/`.
- **Contratos e estados comuns:** `backend/esquemas/`, `backend/servicos/estados.py`, `backend/servicos/autenticacao.py`.
- **Pipeline de dados e RAG:** `engenharia_dados/extracao/`, `engenharia_dados/identidade/`, `engenharia_dados/recuperacao/`, `engenharia_dados/storage/`.
- **Dashboard gerencial:** `superset/` (assets versionados em YAML + configuração embutida).
