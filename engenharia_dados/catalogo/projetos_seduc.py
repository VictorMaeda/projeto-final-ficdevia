# Ingestao idempotente dos projetos e programas atuantes da SEDUC-MT (Bronze, Acervo Estruturado e Gold)
import json
import re
import time
import unicodedata
from typing import Any
from uuid import uuid4

from sqlalchemy import select
from sqlalchemy.orm import Session

from engenharia_dados.banco.modelos_dados import (
    DimDre,
    DimEscolaMt,
    DimProjetoSeduc,
    DocumentoElemento,
    DocumentoVersao,
    FonteAcervo,
)
from engenharia_dados.banco.repositorios_dados import (
    RepositorioGold,
    RepositorioPipelineAuditoria,
)
from engenharia_dados.catalogo.acervo_seduc_web import sincronizar_catalogo_web_fontes
from engenharia_dados.configuracao_dados import ConfiguracaoDados, carregar_configuracao_dados
from engenharia_dados.storage.silo_cliente import ProtocoloStorage, calcular_sha256_bytes

# Fontes web oficiais (100% online para execucao na GCP sem dependencia de arquivos locais)
CATALOGO_FONTES_PROJETOS_SEDUC: list[dict[str, Any]] = [
    {
        "codigo": "WEB_PROJ_01",
        "titulo": "Politicas Educacionais e Projetos Pedagogicos Integrados SEDUC-MT",
        "orgao": "SEDUC-MT",
        "tipo": "Portal/Politicas",
        "servicos": ["OUTROS", "SED01", "SED07"],
        "url": "https://www3.seduc.mt.gov.br/projetos-pedagogicos-integrados/politicas-educacionais",
        "finalidade": "Catalogo dos projetos pedagogicos integrados e programa EducAcao 10 Anos.",
        "prioridade": 1,
    },
    {
        "codigo": "WEB_PROJ_02",
        "titulo": "Decreto Estadual n 1.497/2022 — Institucionalizacao do Programa EducAcao 10 Anos",
        "orgao": "Estado de Mato Grosso / SEDUC-MT",
        "tipo": "Decreto",
        "servicos": ["OUTROS"],
        "url": "https://www3.seduc.mt.gov.br/documents/8125245/28611422/INSTITUCIONALIZA%C3%87%C3%83O.pdf/fb9d70a3-b023-d731-4cd0-58635eb9ebb3",
        "finalidade": "Marco legal das macropoliticas e projetos estrategicos da SEDUC-MT (2022-2032).",
        "prioridade": 1,
    },
    {
        "codigo": "WEB_PROJ_03",
        "titulo": "Revista Educacao 10 Anos SEDUC-MT — 4a Edicao (Dezembro/2026)",
        "orgao": "SEDUC-MT",
        "tipo": "Relatorio/Revista Institucional",
        "servicos": ["OUTROS", "SED07", "SED08", "SED09"],
        "url": "https://www3.seduc.mt.gov.br/documents/d/seduc/seduc-4-edicao-revista-educacao-10-anos-seduc-mt-pdf",
        "finalidade": "Consolidado vigente (dez/2026) das 10 macropoliticas, projetos atuantes, Pre-Enem, Tempo Integral e Transporte Escolar.",
        "prioridade": 1,
    },
    {
        "codigo": "WEB_PROJ_04",
        "titulo": "PADIS-MT — Projeto Aprendizagem Resiliente, Inclusiva e Sustentavel (BIRD)",
        "orgao": "SEDUC-MT / Banco Mundial",
        "tipo": "Portal/Programa",
        "servicos": ["OUTROS", "SED07"],
        "url": "https://www3.seduc.mt.gov.br/padis",
        "finalidade": "Projeto estruturante BIRD para infraestrutura escolar, tecnologia e aprendizagem.",
        "prioridade": 1,
    },
    {
        "codigo": "WEB_PROJ_05",
        "titulo": "ProEscolas — Nucleo de Projetos Educacionais",
        "orgao": "SEDUC-MT",
        "tipo": "Portal/Programa",
        "servicos": ["OUTROS"],
        "url": "https://www3.seduc.mt.gov.br/proescolas?c=8139712&e=8186336",
        "finalidade": "Apresentacao dos projetos financiados pelo Nucleo de Projetos Educacionais.",
        "prioridade": 1,
    },
    {
        "codigo": "WEB_PROJ_06",
        "titulo": "ProEscolas — Educacao Basica e Escola Plena (Tempo Integral)",
        "orgao": "SEDUC-MT",
        "tipo": "Portal/Programa",
        "servicos": ["OUTROS", "SED01"],
        "url": "https://www3.seduc.mt.gov.br/proescolas?c=8139712&e=8186345",
        "finalidade": "Diretrizes da Educacao Basica e modelo de Ensino em Tempo Integral (Escola Plena).",
        "prioridade": 1,
    },
    {
        "codigo": "WEB_PROJ_07",
        "titulo": "Transporte Escolar SEDUC-MT — Zona Rural, Caminho da Escola e Modalidades",
        "orgao": "SEDUC-MT",
        "tipo": "Portal/Programa",
        "servicos": ["OUTROS", "SED07"],
        "url": "https://www3.seduc.mt.gov.br/-/8221725-transporte-escolar",
        "finalidade": "Direito ao transporte escolar rural e fluvial, Caminho da Escola e parceria com municipios.",
        "prioridade": 1,
    },
    {
        "codigo": "WEB_PROJ_08",
        "titulo": "Lei Estadual n 8.469/2006 — Transporte Escolar da Zona Rural de Mato Grosso",
        "orgao": "Estado de Mato Grosso / SEDUC-MT",
        "tipo": "Lei",
        "servicos": ["OUTROS"],
        "url": "https://www3.seduc.mt.gov.br/documents/8125245/9111408/Lei+n%C2%B0%C2%BA+8.469+de+07+de+abril+de+2006.pdf/47e6bd1e-1461-facc-47bb-2c9afe364bdf",
        "finalidade": "Regras legais de execucao e repasse do transporte escolar para alunos da zona rural.",
        "prioridade": 1,
    },
    {
        "codigo": "WEB_PROJ_09",
        "titulo": "Manual de Prestacao de Contas e Gestao do Transporte Escolar",
        "orgao": "SEDUC-MT",
        "tipo": "Manual",
        "servicos": ["OUTROS"],
        "url": "https://www3.seduc.mt.gov.br/documents/8125245/9111408/Manual+transporte+atualizando...pdf/cf1da6b0-5955-41c8-0fdc-e155098299a5",
        "finalidade": "Manual operacional do transporte escolar estadual nos municipios.",
        "prioridade": 2,
    },
    {
        "codigo": "WEB_PROJ_10",
        "titulo": "Instrucao Normativa Transporte Escolar — Educacao Basica",
        "orgao": "SEDUC-MT",
        "tipo": "Instrucao Normativa",
        "servicos": ["OUTROS"],
        "url": "https://www3.seduc.mt.gov.br/documents/8125245/9111408/Instru%C3%A7%C3%A3o+Normativa+2014.pdf/c8a1fd3d-fd2c-3fe1-812e-f87ea29e6a34",
        "finalidade": "Normativa de atendimento ao transporte escolar na Educacao Basica (OCR).",
        "prioridade": 2,
    },
    {
        "codigo": "WEB_PROJ_11",
        "titulo": "Educacao do Campo e Quilombola — Projeto Nucleacao",
        "orgao": "SEDUC-MT",
        "tipo": "Portal/Projeto",
        "servicos": ["OUTROS", "SED07"],
        "url": "https://www3.seduc.mt.gov.br/educacao-do-campo-e-quilombola/projeto-nucleacao",
        "finalidade": "Organizacao de escolas polo rurais com transporte para estudantes do campo.",
        "prioridade": 1,
    },
    {
        "codigo": "WEB_PROJ_12",
        "titulo": "Educacao do Campo e Quilombola — Pedagogia da Alternancia",
        "orgao": "SEDUC-MT",
        "tipo": "Portal/Projeto",
        "servicos": ["OUTROS", "SED01", "SED07"],
        "url": "https://www3.seduc.mt.gov.br/educacao-do-campo-e-quilombola/pedagogia-da-alternancia",
        "finalidade": "Alternativa pedagogica tempo-escola/tempo-comunidade para estudantes de areas rurais distantes.",
        "prioridade": 1,
    },
    {
        "codigo": "WEB_PROJ_13",
        "titulo": "Escolas do Campo e Quilombolas de Tempo Integral",
        "orgao": "SEDUC-MT",
        "tipo": "Portal/Projeto",
        "servicos": ["OUTROS", "SED01", "SED07"],
        "url": "https://www3.seduc.mt.gov.br/educacao-do-campo-e-quilombola/escolas-do-campo-e-quilombolas-de-tempo-integral",
        "finalidade": "Oferta de escolas em tempo integral voltadas as comunidades do campo e quilombolas.",
        "prioridade": 1,
    },
    {
        "codigo": "WEB_PROJ_14",
        "titulo": "Projeto Pre-Enem Digit@l MT — Pagina Oficial SEDUC-MT",
        "orgao": "SEDUC-MT",
        "tipo": "Portal/Projeto",
        "servicos": ["OUTROS", "SED01", "SED08"],
        "url": "https://www3.seduc.mt.gov.br/projetos-pedagogicos-integrados/projeto-pre-enem-digital",
        "finalidade": "Informacoes institucionais e normativas do programa preparatorio Pre-Enem Digit@l MT.",
        "prioridade": 1,
    },
    {
        "codigo": "WEB_PROJ_15",
        "titulo": "Portal MT Cidadao — Ingressar no Pre-Enem Digital (Etapas e Unidades)",
        "orgao": "Governo de MT / SEDUC-MT",
        "tipo": "Catalogo de Servicos",
        "servicos": ["OUTROS", "SED01", "SED07"],
        "url": "https://portal.mt.gov.br/catalog/ingressar-no-pre-enem-digital",
        "finalidade": "Regras, canais de inscricao (MT Cidadao e presencial), auloes nas DREs/DME e escolas estaduais em Cuiaba e interior.",
        "prioridade": 1,
    },
    {
        "codigo": "WEB_PROJ_16",
        "titulo": "Apresentacao Colecao Pre-Enem MT — Livros e Videoaulas",
        "orgao": "SEDUC-MT",
        "tipo": "Apresentacao",
        "servicos": ["OUTROS"],
        "url": "https://www3.seduc.mt.gov.br/documents/8125245/28611361/Apresenta%C3%A7%C3%A3o+Pr%C3%A9-Enem+2023.pdf/e920b0f5-49c5-1a8f-e2d4-b7f7c72936c5",
        "finalidade": "Detalhamento da colecao de 16 livros, simulados e videoaulas via QR Code para o ENEM.",
        "prioridade": 1,
    },
    {
        "codigo": "WEB_PROJ_17",
        "titulo": "Portaria n 726/2022/GS/SEDUC/MT — Funcoes e Projetos (Pre-Enem, Laboratorios, EducArte)",
        "orgao": "SEDUC-MT",
        "tipo": "Portaria",
        "servicos": ["OUTROS"],
        "url": "https://www3.seduc.mt.gov.br/documents/8125245/28611361/Portaria+7262022+GS+SEDUC+MT+-+DAS+FUN%C3%87%C3%95ES+E+PROJETOS.pdf/a555a803-094b-71a3-d8d6-d77b5ac71d03",
        "finalidade": "Regras de coordenacao e professores por polo DRE/DME no Pre-Enem Digit@l e projetos.",
        "prioridade": 2,
    },
    {
        "codigo": "WEB_PROJ_18",
        "titulo": "Edital PSS n 01/2023 — Projeto Pre-Enem Digital MT (Polos das DREs)",
        "orgao": "SEDUC-MT",
        "tipo": "Edital",
        "servicos": ["OUTROS"],
        "url": "https://www3.seduc.mt.gov.br/documents/8125245/28611361/Edital+Pr%C3%A9-Enem+Digital+2023.pdf/865752ca-cae9-0270-fa54-4d1859acc94a",
        "finalidade": "Estrutura de polos nas 15 regionais (DREs/DME) e areas do conhecimento atendidas.",
        "prioridade": 2,
    },
    {
        "codigo": "WEB_PROJ_19",
        "titulo": "Programa Alfabetiza MT — Regime de Colaboracao",
        "orgao": "SEDUC-MT",
        "tipo": "Portal/Programa",
        "servicos": ["OUTROS"],
        "url": "https://www3.seduc.mt.gov.br/alfabetiza",
        "finalidade": "Programa estadual de alfabetizacao na idade certa em regime de colaboracao com municipios.",
        "prioridade": 1,
    },
    {
        "codigo": "WEB_PROJ_20",
        "titulo": "Portal MT — Programa Mais MT Muxirum (Alfabetizacao de Jovens e Adultos)",
        "orgao": "Governo de MT / SEDUC-MT",
        "tipo": "Catalogo de Servicos",
        "servicos": ["OUTROS", "SED08"],
        "url": "https://portal.mt.gov.br/catalog/ingressar-no-programa-mais-mt-muxirum",
        "finalidade": "Alfabetizacao de jovens e adultos a partir de 15 anos em Mato Grosso.",
        "prioridade": 1,
    },
    {
        "codigo": "WEB_PROJ_21",
        "titulo": "Portal MT — Programa Pacto Educativo (Bolsas de Estudo)",
        "orgao": "Governo de MT / SEDUC-MT",
        "tipo": "Catalogo de Servicos",
        "servicos": ["OUTROS"],
        "url": "https://portal.mt.gov.br/catalog/ingressar-no-programa-pacto-educativo",
        "finalidade": "Bolsas de estudo para estudantes da rede estadual em cursos tecnicos e graduacao.",
        "prioridade": 1,
    },
    {
        "codigo": "WEB_PROJ_22",
        "titulo": "Portal MT — Programa Brasil Alfabetizado em MT",
        "orgao": "Governo de MT / SEDUC-MT / MEC",
        "tipo": "Catalogo de Servicos",
        "servicos": ["OUTROS", "SED08"],
        "url": "https://portal.mt.gov.br/catalog/ingressar-no-programa-brasil-alfabetizado",
        "finalidade": "Acao de alfabetizacao de jovens, adultos e idosos em parceria MEC/SEDUC-MT.",
        "prioridade": 2,
    },
    {
        "codigo": "WEB_PROJ_23",
        "titulo": "Plano Estadual de Recomposicao da Aprendizagem (PRA / APA)",
        "orgao": "SEDUC-MT",
        "tipo": "Plano/Projeto",
        "servicos": ["OUTROS"],
        "url": "https://www3.seduc.mt.gov.br/documents/8125245/31087228/Plano+Estadual+de+Recomposi%C3%A7%C3%A3o+da+Aprendizagem.pdf/2efb54d0-8e98-727c-5a7b-c83d4e87fb79",
        "finalidade": "Estrategias de recomposicao de aprendizagem e acompanhamento personalizado (APA).",
        "prioridade": 1,
    },
    {
        "codigo": "WEB_PROJ_24",
        "titulo": "Mediacao Escolar, Busca Ativa e Prevencao ao Abandono",
        "orgao": "SEDUC-MT",
        "tipo": "Portal/Programa",
        "servicos": ["OUTROS", "SED01"],
        "url": "https://www3.seduc.mt.gov.br/mediacao-escolar",
        "finalidade": "Acoes de busca ativa, prevencao ao abandono escolar, Ficha FICAI e cultura de paz.",
        "prioridade": 1,
    },
    {
        "codigo": "WEB_PROJ_25",
        "titulo": "Alimentacao Escolar SEDUC-MT (PNAE e Agricultura Familiar)",
        "orgao": "SEDUC-MT",
        "tipo": "Portal/Programa",
        "servicos": ["OUTROS"],
        "url": "https://www3.seduc.mt.gov.br/alimentacao-escolar",
        "finalidade": "Programa de alimentacao escolar nas unidades da rede estadual de MT.",
        "prioridade": 1,
    },
    {
        "codigo": "WEB_PROJ_26",
        "titulo": "Educacao Escolar Indigena SEDUC-MT",
        "orgao": "SEDUC-MT",
        "tipo": "Portal/Politica",
        "servicos": ["OUTROS", "SED01", "SED07"],
        "url": "https://www3.seduc.mt.gov.br/educacao-escolar-indigena",
        "finalidade": "Atendimento escolar especifico para 44 povos indigenas nos polos das DREs.",
        "prioridade": 1,
    },
    {
        "codigo": "WEB_PROJ_27",
        "titulo": "Avalia MT — Sistema de Avaliacao da Aprendizagem",
        "orgao": "SEDUC-MT",
        "tipo": "Portal/Programa",
        "servicos": ["OUTROS"],
        "url": "https://www3.seduc.mt.gov.br/avalia-mt",
        "finalidade": "Avaliacoes diagnostica, somativa e de fluencia da rede publica de Mato Grosso.",
        "prioridade": 1,
    },
]

# Catalogo estruturado para analytics_gold.dim_projeto_seduc
CATALOGO_PROJETOS_SEDUC: list[dict[str, Any]] = [
    {
        "codigo_projeto": "PROJ_TRANSPORTE_ESCOLAR",
        "nome": "Transporte Escolar Estadual e do Campo (Sistema Transcolar / Caminho da Escola)",
        "eixo_tematico": "Regime de Colaboracao / Acesso e Permanencia",
        "resumo": (
            "Garante deslocamento gratuito (rodoviario e fluvial) a estudantes da Educacao Basica "
            "residentes na zona rural, areas de dificil acesso ou com deficiencia/mobilidade reduzida, "
            "por meio de repasses aos 142 municipios (Lei 8.469/2006), gestao georreferenciada no "
            "Sistema Transcolar e frota do Programa Caminho da Escola, alem de atendimento especifico "
            "a escolas especializadas de Cuiaba e Varzea Grande."
        ),
        "publico_alvo": "Estudantes da Educacao Basica residentes na zona rural, locais de dificil acesso e estudantes com deficiencia ou mobilidade reduzida",
        "modalidade_atendimento": "Transporte rodoviario e fluvial (onibus escolares e rotas municipais/estaduais)",
        "abrangencia_territorial": "Todos os 142 municipios de Mato Grosso (interior e zona rural) e escolas especializadas de Cuiaba/Varzea Grande",
        "como_acessar": (
            "1) Solicitar inclusao na rota junto a secretaria da escola estadual de matricula ou a "
            "Secretaria Municipal de Educacao do municipio de residencia (regime de colaboracao); "
            "2) Informar endereco rural/ponto de referencia para georreferenciamento no Sistema Transcolar; "
            "3) Em caso de dificuldade de acesso ou ausencia de rota, acionar a Comissao Municipal de "
            "Transporte Escolar, a DRE da regiao ou a Ouvidoria SEDUC."
        ),
        "canais_contato": "Escola estadual de matricula / Secretaria Municipal de Educacao / Ouvidoria SEDUC (65) 3613-6430 / Help Desk 0800 065 1717",
        "servicos_relacionados": ["SED01", "SED07", "SED09", "OUTROS"],
        "palavras_chave": [
            "transporte escolar",
            "interior",
            "zona rural",
            "longe da escola",
            "onibus escolar",
            "fluvial",
            "caminho da escola",
            "transcolar",
            "dificil acesso",
            "mobilidade reduzida",
            "deslocamento",
            "rota",
        ],
        "fontes_codigo": ["WEB_PROJ_07", "WEB_PROJ_08", "WEB_PROJ_09", "WEB_PROJ_10", "WEB_PROJ_03"],
        "url_oficial": "https://www3.seduc.mt.gov.br/-/8221725-transporte-escolar",
        "status_vigencia": "vigente",
    },
    {
        "codigo_projeto": "PROJ_PEDAGOGIA_ALTERNANCIA",
        "nome": "Pedagogia da Alternancia (Educacao do Campo)",
        "eixo_tematico": "Equidade e Diversidade",
        "resumo": (
            "Alternativa pedagogica voltada a estudantes de comunidades rurais distantes das sedes escolares, "
            "alternando periodos presenciais na unidade escolar (tempo-escola) e atividades formativas "
            "orientadas na propriedade/comunidade (tempo-comunidade), reduzindo a necessidade de longos "
            "deslocamentos diarios."
        ),
        "publico_alvo": "Estudantes residentes em zonas rurais, assentamentos e comunidades do campo no interior de MT",
        "modalidade_atendimento": "Presencial em ciclos alternados (tempo-escola e tempo-comunidade)",
        "abrangencia_territorial": "Escolas do campo no interior de Mato Grosso",
        "como_acessar": (
            "Verificar na DRE regional ou na escola do campo mais proxima a disponibilidade de turmas "
            "em Pedagogia da Alternancia durante o periodo de matricula ou transferencia."
        ),
        "canais_contato": "Coordenacao da Escola do Campo / DRE regional / (65) 3613-6430",
        "servicos_relacionados": ["SED01", "SED07", "OUTROS"],
        "palavras_chave": [
            "zona rural",
            "interior",
            "longe da escola",
            "campo",
            "alternancia",
            "transporte",
            "assentamento",
        ],
        "fontes_codigo": ["WEB_PROJ_12", "WEB_PROJ_03"],
        "url_oficial": "https://www3.seduc.mt.gov.br/educacao-do-campo-e-quilombola/pedagogia-da-alternancia",
        "status_vigencia": "vigente",
    },
    {
        "codigo_projeto": "PROJ_NUCLEACAO_CAMPO",
        "nome": "Projeto Nucleacao e Escolas do Campo de Tempo Integral",
        "eixo_tematico": "Equidade e Diversidade",
        "resumo": (
            "Organiza o atendimento educacional em unidades-polo do campo (escolas nucleadas e escolas "
            "do campo/quilombolas de tempo integral) integradas ao transporte escolar rural para "
            "garantir acesso e permanencia a alunos de comunidades rurais dispersas."
        ),
        "publico_alvo": "Estudantes de comunidades rurais e quilombolas no interior de Mato Grosso",
        "modalidade_atendimento": "Presencial em escolas nucleadas e unidades do campo de tempo integral com transporte associado",
        "abrangencia_territorial": "Municipios do interior de Mato Grosso com atendimento rural e quilombola",
        "como_acessar": (
            "Consultar a escola estadual da regiao, a Secretaria Municipal de Educacao ou a DRE responsavel "
            "para verificar a unidade nucleada de referencia e a linha de transporte rural vinculada."
        ),
        "canais_contato": "DRE regional / Secretaria Municipal de Educacao",
        "servicos_relacionados": ["SED01", "SED07", "OUTROS"],
        "palavras_chave": [
            "nucleacao",
            "zona rural",
            "interior",
            "longe da escola",
            "transporte",
            "quilombola",
            "escola do campo",
        ],
        "fontes_codigo": ["WEB_PROJ_11", "WEB_PROJ_13"],
        "url_oficial": "https://www3.seduc.mt.gov.br/educacao-do-campo-e-quilombola/projeto-nucleacao",
        "status_vigencia": "vigente",
    },
    {
        "codigo_projeto": "PROJ_PRE_ENEM_DIGITAL",
        "nome": "Projeto Pre-Enem Digit@l MT",
        "eixo_tematico": "Desenvolvimento Educacional",
        "resumo": (
            "Curso preparatorio gratuito para o ENEM destinado prioritariamente a estudantes do 3o ano do "
            "Ensino Medio e 2o ano do Ensino Medio EJA da rede estadual (com acoes para 2o ano e simulados). "
            "Oferta auloes presenciais semanais nos polos das 14 DREs e da Diretoria Metropolitana de "
            "Educacao (DME — Cuiaba e Varzea Grande), auloes itinerantes, colecao didatica impressa com "
            "videoaulas via QR Code, plataforma digital (AVA / Conecta Enem) e canal no YouTube."
        ),
        "publico_alvo": "Estudantes do Ensino Medio (especialmente 3o ano e EJA Medio) da rede estadual de Mato Grosso",
        "modalidade_atendimento": "Hibrida: Presencial (auloes semanais e plantoes em polos da DME Cuiaba/VG e DREs) e Online (AVA e YouTube)",
        "abrangencia_territorial": "Cuiaba e Varzea Grande (DME Metropolitana) e polos das 14 DREs em todo o estado",
        "como_acessar": (
            "1) Pelo aplicativo MT Cidadao: Servicos -> SEDUC -> 'Ingressar no Pre-ENEM digital' -> Solicitar novo servico; "
            "2) Presencialmente: procurar a Coordenacao Pedagogica da escola estadual onde o estudante esta matriculado "
            "(em Cuiaba ha 66 escolas estaduais vinculadas a DME Metropolitana); "
            "3) Para confirmar os polos presenciais de auloes aos sabados em Cuiaba, consultar a escola ou a DME Metropolitana."
        ),
        "canais_contato": "Coordenacao Pedagogica da escola / DME Metropolitana Cuiaba cba.coger@edu.mt.gov.br / (65) 3613-2524 / 0800 065 1717",
        "servicos_relacionados": ["SED01", "SED07", "SED08", "OUTROS"],
        "palavras_chave": [
            "enem",
            "pre-enem",
            "pre enem",
            "vestibular",
            "preparatorio",
            "cuiaba",
            "metropolitana",
            "dme",
            "auloes",
            "simulado",
            "redacao",
            "conecta enem",
            "mt cidadao",
            "ensino medio",
        ],
        "fontes_codigo": ["WEB_PROJ_14", "WEB_PROJ_15", "WEB_PROJ_16", "WEB_PROJ_17", "WEB_PROJ_18", "WEB_PROJ_03"],
        "url_oficial": "https://www3.seduc.mt.gov.br/projetos-pedagogicos-integrados/projeto-pre-enem-digital",
        "status_vigencia": "vigente",
    },
    {
        "codigo_projeto": "PROJ_TEMPO_INTEGRAL",
        "nome": "Escolas de Tempo Integral e Escolas Vocacionadas (Escola Plena)",
        "eixo_tematico": "Curriculo Ampliado",
        "resumo": (
            "Rede de escolas estaduais de tempo integral (96 unidades em funcionamento, incluindo 22 "
            "Escolas Vocacionadas a Esporte, Tecnologia, Linguas Estrangeiras e Artes) com jornada ampliada, "
            "tutoria, projeto de vida, eletivas, tres alimentacoes diarias e preparacao academica integral "
            "para o Ensino Medio e ENEM."
        ),
        "publico_alvo": "Estudantes do Ensino Fundamental e Ensino Medio da rede estadual (incluindo Cuiaba e interior)",
        "modalidade_atendimento": "Presencial em tempo integral",
        "abrangencia_territorial": "Cuiaba, Varzea Grande e municipios polo de Mato Grosso",
        "como_acessar": (
            "Selecionar unidade estadual com oferta de Tempo Integral no sistema Matricula Web durante o "
            "periodo de matricula ou transferencia, ou consultar a lista de escolas estaduais por municipio."
        ),
        "canais_contato": "Matricula Web (matricula.seduc.mt.gov.br) / DME ou DRE regional",
        "servicos_relacionados": ["SED01", "SED02", "SED07", "OUTROS"],
        "palavras_chave": [
            "tempo integral",
            "escola plena",
            "vocacionada",
            "ensino medio",
            "enem",
            "cuiaba",
            "esporte",
            "tecnologia",
            "linguas",
        ],
        "fontes_codigo": ["WEB_PROJ_06", "WEB_PROJ_03"],
        "url_oficial": "https://www3.seduc.mt.gov.br/proescolas?c=8139712&e=8186345",
        "status_vigencia": "vigente",
    },
    {
        "codigo_projeto": "PROJ_EDUCACAO_10_ANOS",
        "nome": "Programa EducAcao 10 Anos (Decreto n 1.497/2022)",
        "eixo_tematico": "Planejamento Estrategico",
        "resumo": (
            "Programa guarda-chuva de 10 macropoliticas publicas educacionais (2022-2032) que organiza as "
            "iniciativas de alfabetizacao, ensino medio, recomposicao da aprendizagem, tempo integral, "
            "equidade, transporte escolar, infraestrutura e valorizacao profissional em Mato Grosso."
        ),
        "publico_alvo": "Toda a comunidade escolar das redes estadual e municipais de Mato Grosso",
        "modalidade_atendimento": "Politica publica estadual integrada",
        "abrangencia_territorial": "Todo o Estado de Mato Grosso",
        "como_acessar": "Consultar os projetos especificos vinculados a cada macropolitica no portal da SEDUC-MT.",
        "canais_contato": "www3.seduc.mt.gov.br/politicas-educacionais",
        "servicos_relacionados": ["OUTROS"],
        "palavras_chave": ["educacao 10 anos", "macropoliticas", "projetos", "programas", "ideb"],
        "fontes_codigo": ["WEB_PROJ_01", "WEB_PROJ_02", "WEB_PROJ_03"],
        "url_oficial": "https://www3.seduc.mt.gov.br/projetos-pedagogicos-integrados/politicas-educacionais",
        "status_vigencia": "vigente",
    },
    {
        "codigo_projeto": "PROJ_PADIS_BIRD",
        "nome": "PADIS-MT — Projeto Aprendizagem Resiliente, Inclusiva e Sustentavel (BIRD)",
        "eixo_tematico": "Infraestrutura e Inovacao",
        "resumo": (
            "Projeto financiado em parceria com o Banco Mundial (BIRD) voltado a transformacao digital, "
            "eficiencia energetica, climatizacao, construcao/modernizacao de unidades escolares e "
            "melhoria dos indicadores de aprendizagem e alfabetizacao."
        ),
        "publico_alvo": "Estudantes, gestores e unidades escolares da rede publica de MT",
        "modalidade_atendimento": "Investimento estruturante e pedagogico nas unidades escolares",
        "abrangencia_territorial": "Rede estadual e regime de colaboracao em Mato Grosso",
        "como_acessar": "Informacoes, salvaguardas e mecanismo de atendimento no portal PADIS SEDUC-MT.",
        "canais_contato": "www3.seduc.mt.gov.br/padis / Ouvidoria SEDUC",
        "servicos_relacionados": ["OUTROS", "SED07"],
        "palavras_chave": ["padis", "bird", "banco mundial", "infraestrutura", "tecnologia", "obras"],
        "fontes_codigo": ["WEB_PROJ_04", "WEB_PROJ_03"],
        "url_oficial": "https://www3.seduc.mt.gov.br/padis",
        "status_vigencia": "vigente",
    },
    {
        "codigo_projeto": "PROJ_ALFABETIZA_MT",
        "nome": "Programa Alfabetiza MT",
        "eixo_tematico": "Regime de Colaboracao",
        "resumo": (
            "Programa estrategico estadual em regime de colaboracao com os 142 municipios para assegurar "
            "a alfabetizacao das criancas na idade certa (ate o 2o ano do Ensino Fundamental), com "
            "material didatico estruturado, formacao de professores, avaliacao de fluencia e premiacao."
        ),
        "publico_alvo": "Estudantes dos anos iniciais do Ensino Fundamental e redes municipais/estaduais",
        "modalidade_atendimento": "Presencial nas escolas participantes com apoio tecnico aos municipios",
        "abrangencia_territorial": "142 municipios de Mato Grosso",
        "como_acessar": "Atendimento automatico nas escolas publicas dos municipios aderentes ao regime de colaboracao.",
        "canais_contato": "Secretaria Municipal de Educacao / SARC SEDUC-MT",
        "servicos_relacionados": ["SED01", "OUTROS"],
        "palavras_chave": ["alfabetiza", "alfabetizacao", "regime de colaboracao", "leitura", "fundamental"],
        "fontes_codigo": ["WEB_PROJ_19", "WEB_PROJ_03"],
        "url_oficial": "https://www3.seduc.mt.gov.br/alfabetiza",
        "status_vigencia": "vigente",
    },
    {
        "codigo_projeto": "PROJ_RECOMPOSICAO_PRA_APA",
        "nome": "Programa de Recomposicao da Aprendizagem (PRA) e Projeto APA",
        "eixo_tematico": "Desenvolvimento Educacional",
        "resumo": (
            "Acoes de recomposicao das aprendizagens em Lingua Portuguesa e Matematica para Ensino "
            "Fundamental e Medio (PRA-MT, Acompanhamento Personalizado da Aprendizagem - APA, Mentoria "
            "entre Pares, Projeto Travessias e plataformas Matific e Letrus)."
        ),
        "publico_alvo": "Estudantes do Ensino Fundamental e Ensino Medio da rede estadual",
        "modalidade_atendimento": "Presencial na unidade escolar e apoio por plataformas digitais",
        "abrangencia_territorial": "Escolas da rede estadual em todo o Mato Grosso",
        "como_acessar": "Procurar a coordenacao pedagogica da escola estadual onde o estudante esta matriculado.",
        "canais_contato": "Escola estadual de matricula / DRE regional",
        "servicos_relacionados": ["SED01", "OUTROS"],
        "palavras_chave": ["recomposicao", "reforco", "aprendizagem", "apa", "pra", "matematica", "redacao", "letrus", "matific"],
        "fontes_codigo": ["WEB_PROJ_23", "WEB_PROJ_01", "WEB_PROJ_03"],
        "url_oficial": "https://www3.seduc.mt.gov.br/documents/8125245/31087228/Plano+Estadual+de+Recomposi%C3%A7%C3%A3o+da+Aprendizagem.pdf/2efb54d0-8e98-727c-5a7b-c83d4e87fb79",
        "status_vigencia": "vigente",
    },
    {
        "codigo_projeto": "PROJ_BUSCA_ATIVA_MEDIACAO",
        "nome": "Mediacao Escolar, Busca Ativa e Cultura de Paz",
        "eixo_tematico": "Acesso e Permanencia / Cultura de Paz",
        "resumo": (
            "Nucleo de Mediacao Escolar, Busca Ativa Escolar (Ficha FICAI Online, combate a evasao e "
            "infrequencia), Prevencao da Violencia e Programa Escola da Familia para assegurar "
            "permanencia e bem-estar dos estudantes."
        ),
        "publico_alvo": "Estudantes em risco de evasao/abandono, familias e comunidade escolar",
        "modalidade_atendimento": "Presencial nas escolas e articulacao intersetorial com rede de protecao",
        "abrangencia_territorial": "Rede estadual e municipios de Mato Grosso",
        "como_acessar": "Procurar a direcao/coordenacao da escola, o Nucleo de Mediacao Escolar da DRE ou a Ouvidoria.",
        "canais_contato": "Ouvidoria SEDUC (65) 3613-6430 / www3.seduc.mt.gov.br/mediacao-escolar",
        "servicos_relacionados": ["SED01", "SED03", "OUTROS"],
        "palavras_chave": ["busca ativa", "evasao", "abandono", "mediacao", "violencia", "ficai", "escola da familia"],
        "fontes_codigo": ["WEB_PROJ_24", "WEB_PROJ_03"],
        "url_oficial": "https://www3.seduc.mt.gov.br/mediacao-escolar",
        "status_vigencia": "vigente",
    },
    {
        "codigo_projeto": "PROJ_ALIMENTACAO_ESCOLAR",
        "nome": "Alimentacao Escolar Estadual (PNAE e Agricultura Familiar)",
        "eixo_tematico": "Acesso e Permanencia",
        "resumo": (
            "Fornecimento de alimentacao escolar balanceada em todas as unidades estaduais (incluindo "
            "refeicoes diarias integrais nas Escolas Plenas), com cardapios por nutricionistas e "
            "compras da agricultura familiar."
        ),
        "publico_alvo": "Todos os estudantes matriculados na Educacao Basica da rede estadual",
        "modalidade_atendimento": "Presencial nas unidades escolares",
        "abrangencia_territorial": "Todas as escolas estaduais de Mato Grosso",
        "como_acessar": "Beneficio universal aos estudantes matriculados na unidade escolar.",
        "canais_contato": "Direcao escolar / CAE-MT / www3.seduc.mt.gov.br/alimentacao-escolar",
        "servicos_relacionados": ["SED01", "OUTROS"],
        "palavras_chave": ["alimentacao", "merenda", "pnae", "agricultura familiar", "nutricao"],
        "fontes_codigo": ["WEB_PROJ_25", "WEB_PROJ_03"],
        "url_oficial": "https://www3.seduc.mt.gov.br/alimentacao-escolar",
        "status_vigencia": "vigente",
    },
    {
        "codigo_projeto": "PROJ_MAIS_MT_MUXIRUM",
        "nome": "Programa Mais MT Muxirum e Brasil Alfabetizado",
        "eixo_tematico": "Equidade e Diversidade",
        "resumo": (
            "Programas de alfabetizacao de jovens, adultos e idosos (15 anos ou mais) em Mato Grosso, "
            "integrados a oferta de Educacao de Jovens e Adultos (EJA) e ao Exame Certificador de EJA."
        ),
        "publico_alvo": "Jovens, adultos e idosos a partir de 15 anos nao alfabetizados ou sem conclusao da escolaridade basica",
        "modalidade_atendimento": "Presencial em turmas nos municipios e inscricao via Portal MT / MT Cidadao",
        "abrangencia_territorial": "Municipios de Mato Grosso",
        "como_acessar": "Acessar o servico no aplicativo MT Cidadao / Portal MT ou procurar uma escola estadual com oferta EJA/DRE.",
        "canais_contato": "Portal MT Cidadao / eja@edu.mt.gov.br / DRE regional",
        "servicos_relacionados": ["SED08", "SED05", "OUTROS"],
        "palavras_chave": ["muxirum", "alfabetizacao", "eja", "adultos", "brasil alfabetizado", "certificado"],
        "fontes_codigo": ["WEB_PROJ_20", "WEB_PROJ_22", "WEB_PROJ_03"],
        "url_oficial": "https://portal.mt.gov.br/catalog/ingressar-no-programa-mais-mt-muxirum",
        "status_vigencia": "vigente",
    },
    {
        "codigo_projeto": "PROJ_PACTO_EDUCATIVO",
        "nome": "Programa Pacto Educativo (Bolsas de Estudo)",
        "eixo_tematico": "Cultura de Paz / Oportunidades",
        "resumo": (
            "Parcerias para oferta de bolsas de estudo a estudantes e egressos da rede estadual de Mato Grosso, "
            "abrangendo cursos tecnicos profissionalizantes, graduacao e pos-graduacao."
        ),
        "publico_alvo": "Estudantes e egressos da rede estadual de ensino de Mato Grosso",
        "modalidade_atendimento": "Online (MT Cidadao) e instituicoes parceiras",
        "abrangencia_territorial": "Todo o Estado de Mato Grosso",
        "como_acessar": "Solicitar pelo aplicativo MT Cidadao ou Portal MT conforme editais e vagas disponiveis.",
        "canais_contato": "Portal MT (portal.mt.gov.br) / 0800 065 1717",
        "servicos_relacionados": ["SED05", "OUTROS"],
        "palavras_chave": ["pacto educativo", "bolsa", "curso tecnico", "graduacao", "faculdade", "enem"],
        "fontes_codigo": ["WEB_PROJ_21", "WEB_PROJ_03"],
        "url_oficial": "https://portal.mt.gov.br/catalog/ingressar-no-programa-pacto-educativo",
        "status_vigencia": "vigente",
    },
    {
        "codigo_projeto": "PROJ_LINGUAS_INTERCAMBIO",
        "nome": "Mais Ingles MT, Mais Idiomas e Intercambio Mato Grosso no Mundo",
        "eixo_tematico": "Desenvolvimento Educacional",
        "resumo": (
            "Politica de linguas estrangeiras com plataforma Mais Ingles (9o ano ao Ensino Medio), "
            "certificacao TOEFL (Mais Ingles Certifica), cursos de diversos idiomas (Mais Idiomas), "
            "Escolas Vocacionadas as Linguas e programa de intercambio internacional Mato Grosso no Mundo."
        ),
        "publico_alvo": "Estudantes da rede estadual (9o ano do Fundamental e Ensino Medio)",
        "modalidade_atendimento": "Plataforma digital + aulas nas escolas estaduais e Escolas Vocacionadas",
        "abrangencia_territorial": "Rede estadual de Mato Grosso (incluindo Cuiaba)",
        "como_acessar": "Acesso via escola estadual de matricula e editais especificos de intercambio.",
        "canais_contato": "Escola estadual / www3.seduc.mt.gov.br/editais",
        "servicos_relacionados": ["SED01", "OUTROS"],
        "palavras_chave": ["ingles", "idiomas", "intercambio", "mato grosso no mundo", "toefl", "linguas"],
        "fontes_codigo": ["WEB_PROJ_03", "WEB_PROJ_01"],
        "url_oficial": "https://www3.seduc.mt.gov.br/projetos-pedagogicos-integrados/politicas-educacionais",
        "status_vigencia": "vigente",
    },
    {
        "codigo_projeto": "PROJ_EDUCACAO_INDIGENA",
        "nome": "Educacao Escolar Indigena SEDUC-MT",
        "eixo_tematico": "Equidade e Diversidade",
        "resumo": (
            "Atendimento escolar especifico, diferenciado, bilingue e intercultural para 44 povos indigenas "
            "em aldeias distribuidas pelos polos das DREs, com materiais proprios e curriculo integrado."
        ),
        "publico_alvo": "Estudantes indigenas da Educacao Basica em Mato Grosso",
        "modalidade_atendimento": "Presencial nas escolas estaduais indigenas",
        "abrangencia_territorial": "Aldeias e polos das DREs em Mato Grosso",
        "como_acessar": "Matricula direta na escola estadual indigena ou orientacao na DRE correspondente.",
        "canais_contato": "DRE regional / COEI SEDUC-MT / www3.seduc.mt.gov.br/educacao-escolar-indigena",
        "servicos_relacionados": ["SED01", "SED07", "OUTROS"],
        "palavras_chave": ["indigena", "aldeia", "povos indigenas", "intercultural", "bilingue"],
        "fontes_codigo": ["WEB_PROJ_26", "WEB_PROJ_03"],
        "url_oficial": "https://www3.seduc.mt.gov.br/educacao-escolar-indigena",
        "status_vigencia": "vigente",
    },
    {
        "codigo_projeto": "PROJ_AVALIA_MT",
        "nome": "Avalia MT — Avaliacao da Aprendizagem",
        "eixo_tematico": "Avaliacao",
        "resumo": (
            "Sistema estadual de avaliacao diagnostica, de fluencia leitora, somativa e de saida "
            "para acompanhamento da aprendizagem nas redes estadual e municipais."
        ),
        "publico_alvo": "Estudantes e equipes pedagogicas da rede publica de Mato Grosso",
        "modalidade_atendimento": "Aplicacao nas unidades escolares",
        "abrangencia_territorial": "Todo o Estado de Mato Grosso",
        "como_acessar": "Aplicado diretamente nas escolas publicas conforme calendario oficial da SEDUC-MT.",
        "canais_contato": "www3.seduc.mt.gov.br/avalia-mt",
        "servicos_relacionados": ["OUTROS"],
        "palavras_chave": ["avalia mt", "avaliacao", "fluencia", "saeb", "ideb", "diagnostica"],
        "fontes_codigo": ["WEB_PROJ_27", "WEB_PROJ_03"],
        "url_oficial": "https://www3.seduc.mt.gov.br/avalia-mt",
        "status_vigencia": "vigente",
    },
    {
        "codigo_projeto": "PROJ_PROESCOLAS_NUCLEO",
        "nome": "ProEscolas — Nucleo de Projetos Educacionais (EducArte, Hortas, Gremio)",
        "eixo_tematico": "Desenvolvimento Educacional / Curriculo Ampliado",
        "resumo": (
            "Conjunto de projetos pedagogicos interligados ao curriculo, incluindo EducArte (musica e "
            "artes), Biblioteca Integradora, Hortas Escolares, Gremio Estudantil, Jovem Senador e "
            "Condutores do Amanha (educacao no transito)."
        ),
        "publico_alvo": "Estudantes e escolas da rede estadual de Mato Grosso",
        "modalidade_atendimento": "Presencial nas unidades escolares participantes",
        "abrangencia_territorial": "Escolas da rede estadual em todo o Estado",
        "como_acessar": "Consultar a direcao e o CDCE da escola estadual para adesao e participacao.",
        "canais_contato": "Escola estadual / www3.seduc.mt.gov.br/proescolas?c=8139712&e=8186336",
        "servicos_relacionados": ["OUTROS"],
        "palavras_chave": ["proescolas", "educarte", "hortas", "gremio", "biblioteca", "musica", "cultura"],
        "fontes_codigo": ["WEB_PROJ_05", "WEB_PROJ_01", "WEB_PROJ_03"],
        "url_oficial": "https://www3.seduc.mt.gov.br/proescolas?c=8139712&e=8186336",
        "status_vigencia": "vigente",
    },
]

_STOPWORDS_PT = {
    "a",
    "ao",
    "aos",
    "aqui",
    "as",
    "com",
    "como",
    "da",
    "das",
    "de",
    "do",
    "dos",
    "e",
    "em",
    "eu",
    "meu",
    "minha",
    "na",
    "nas",
    "no",
    "nos",
    "o",
    "onde",
    "os",
    "ou",
    "para",
    "pelo",
    "pela",
    "pra",
    "pro",
    "quais",
    "qual",
    "que",
    "se",
    "tenho",
    "um",
    "uma",
    "colocar",
    "posso",
    "filho",
    "filha",
    "sobre",
}

_EXPANSAO_CONSULTA: dict[str, tuple[str, ...]] = {
    "interior": ("rural", "campo", "municipio", "municipios", "transporte", "nucleacao", "alternancia"),
    "longe": ("rural", "transporte", "dificil", "campo", "alternancia", "nucleacao"),
    "transporte": ("onibus", "fluvial", "caminho", "transcolar", "rural"),
    "enem": ("pre-enem", "vestibular", "ensino medio", "auloes", "simulado", "tempo integral"),
    "preparar": ("pre-enem", "recomposicao", "enem", "auloes"),
    "cuiaba": ("metropolitana", "dme", "cuiaba"),
}


def _normalizar_texto(texto: str) -> str:
    nfkd = unicodedata.normalize("NFKD", texto or "")
    sem_acento = "".join(c for c in nfkd if not unicodedata.combining(c))
    return sem_acento.lower()


def _extrair_tokens_relevantes(consulta: str) -> list[str]:
    norm = _normalizar_texto(consulta)
    brutos = [t for t in re.findall(r"[a-z0-9]+", norm) if len(t) >= 3 and t not in _STOPWORDS_PT]
    expandidos: list[str] = []
    vistos: set[str] = set()
    for tok in brutos:
        if tok not in vistos:
            expandidos.append(tok)
            vistos.add(tok)
        for sin in _EXPANSAO_CONSULTA.get(tok, ()):
            if sin not in vistos:
                expandidos.append(sin)
                vistos.add(sin)
    return expandidos


def construir_registros_projetos_gold() -> list[dict[str, Any]]:
    """Prepara os registros do catalogo de projetos SEDUC-MT com row_hash deterministico."""
    registros: list[dict[str, Any]] = []
    for item in CATALOGO_PROJETOS_SEDUC:
        carga_hash = {k: v for k, v in item.items()}
        row_hash = calcular_sha256_bytes(
            json.dumps(carga_hash, sort_keys=True, ensure_ascii=False).encode("utf-8")
        )
        registros.append({**item, "row_hash": row_hash})
    return registros


def sincronizar_projetos_seduc(
    sessao: Session,
    storage: ProtocoloStorage,
    *,
    extrair_elementos: bool = True,
    apenas_catalogo_gold: bool = False,
    config: ConfiguracaoDados | None = None,
) -> dict[str, Any]:
    """Ingere fontes web oficiais dos projetos da SEDUC-MT (Bronze/Acervo) e popula dim_projeto_seduc (Gold)."""
    cfg = config or carregar_configuracao_dados()
    batch_id = f"proj-{uuid4().hex[:8]}"
    inicio = time.monotonic()

    registros_gold = construir_registros_projetos_gold()
    gravados_gold, ignorados_gold = RepositorioGold(sessao).upsert_projetos_seduc(registros_gold)
    duracao_gold_ms = int((time.monotonic() - inicio) * 1000)

    RepositorioPipelineAuditoria(sessao).registrar_execucao(
        batch_id=batch_id,
        pipeline_nome="sincronizar_dim_projeto_seduc",
        ferramenta="python",
        etapa="analytics_gold",
        status="concluida",
        registros_lidos=len(registros_gold),
        registros_gravados=gravados_gold,
        registros_duplicados_ignorados=ignorados_gold,
        duracao_ms=duracao_gold_ms,
        detalhes={"tabela": "analytics_gold.dim_projeto_seduc"},
    )
    sessao.commit()

    saida: dict[str, Any] = {
        "batch_id_gold": batch_id,
        "projetos_gold": {
            "total": len(registros_gold),
            "gravados": gravados_gold,
            "ignorados": ignorados_gold,
        },
    }

    if not apenas_catalogo_gold:
        resumo_web = sincronizar_catalogo_web_fontes(
            sessao,
            storage,
            CATALOGO_FONTES_PROJETOS_SEDUC,
            pipeline_nome="sincronizar_projetos_seduc_web",
            origem_detalhe="catalogo_projetos_atuantes_seduc",
            extrair_elementos=extrair_elementos,
            timeout_minimo=90.0,
            config=cfg,
        )
        saida["fontes_web"] = resumo_web.__dict__

    return saida


def consultar_projetos_seduc(
    sessao: Session,
    consulta: str,
    *,
    municipio: str | None = None,
    limite_projetos: int = 5,
    limite_trechos: int = 8,
) -> dict[str, Any]:
    """Consulta projetos atuantes (Gold), trechos documentais vigentes (Acervo) e unidades locais (Cuiaba/interior)."""
    tokens = _extrair_tokens_relevantes(consulta)
    projetos_db = list(
        sessao.scalars(
            select(DimProjetoSeduc).where(DimProjetoSeduc.status_vigencia == "vigente")
        ).all()
    )

    ranqueados: list[tuple[int, DimProjetoSeduc]] = []
    for proj in projetos_db:
        palavras = " ".join(proj.palavras_chave or [])
        base_busca = _normalizar_texto(
            f"{proj.nome} {proj.eixo_tematico} {proj.resumo} {proj.publico_alvo} "
            f"{proj.modalidade_atendimento} {proj.abrangencia_territorial} {proj.como_acessar} {palavras}"
        )
        pontos = 0
        for tok in tokens:
            if tok in _normalizar_texto(proj.nome):
                pontos += 4
            if tok in _normalizar_texto(palavras):
                pontos += 3
            if tok in base_busca:
                pontos += 1
        if pontos > 0:
            ranqueados.append((pontos, proj))

    ranqueados.sort(key=lambda par: (-par[0], par[1].codigo_projeto))
    projetos_selecionados = [p for _, p in ranqueados[:limite_projetos]]
    codigos_fontes = {
        cod
        for proj in projetos_selecionados
        for cod in (proj.fontes_codigo or [])
    }

    # Busca trechos estruturados vigentes no acervo_estruturado relacionados aos projetos/tokens
    stmt_elementos = (
        select(DocumentoElemento, FonteAcervo)
        .join(DocumentoVersao, DocumentoElemento.versao_documento_id == DocumentoVersao.id)
        .join(FonteAcervo, DocumentoVersao.fonte_id == FonteAcervo.id)
        .where(
            DocumentoVersao.vigente.is_(True),
            FonteAcervo.autorizado.is_(True),
        )
    )
    if codigos_fontes:
        stmt_elementos = stmt_elementos.where(FonteAcervo.codigo_documento.in_(codigos_fontes))

    municipio_norm = _normalizar_texto(municipio or "")
    if not municipio_norm and "cuiaba" in _normalizar_texto(consulta):
        municipio_norm = "cuiaba"

    trechos_ranqueados: list[tuple[int, DocumentoElemento, FonteAcervo]] = []
    for elem, fonte in sessao.execute(stmt_elementos).all():
        texto_norm = _normalizar_texto(f"{elem.secao_hierarquia or ''} {elem.conteudo_texto}")
        pontos = sum(1 for tok in tokens if tok in texto_norm)
        if municipio_norm and municipio_norm in texto_norm:
            pontos += 3
        if pontos > 0:
            trechos_ranqueados.append((pontos, elem, fonte))

    trechos_ranqueados.sort(key=lambda t: (-t[0], t[2].codigo_documento, t[1].ordem))

    dres_locais: list[dict[str, Any]] = []
    escolas_locais: list[dict[str, Any]] = []
    if municipio_norm:
        for dre in sessao.scalars(select(DimDre).where(DimDre.vigente.is_(True))).all():
            if municipio_norm in _normalizar_texto(f"{dre.nome} {dre.municipio_sede or ''}"):
                dres_locais.append(
                    {
                        "codigo_dre": dre.codigo_dre,
                        "nome": dre.nome,
                        "municipio_sede": dre.municipio_sede,
                        "endereco": dre.endereco,
                        "telefone": dre.telefone,
                        "email": dre.email,
                    }
                )
        for esc in sessao.scalars(select(DimEscolaMt).where(DimEscolaMt.is_current.is_(True))).all():
            if municipio_norm in _normalizar_texto(esc.no_municipio):
                escolas_locais.append(
                    {
                        "co_entidade": esc.co_entidade,
                        "nome": esc.no_entidade,
                        "municipio": esc.no_municipio,
                        "etapas_ofertadas": esc.etapas_ofertadas,
                        "tempo_integral": esc.tempo_integral,
                    }
                )
                if len(escolas_locais) >= 15:
                    break

    return {
        "consulta": consulta,
        "tokens": tokens,
        "projetos": [
            {
                "codigo_projeto": p.codigo_projeto,
                "nome": p.nome,
                "eixo_tematico": p.eixo_tematico,
                "resumo": p.resumo,
                "publico_alvo": p.publico_alvo,
                "modalidade_atendimento": p.modalidade_atendimento,
                "abrangencia_territorial": p.abrangencia_territorial,
                "como_acessar": p.como_acessar,
                "canais_contato": p.canais_contato,
                "url_oficial": p.url_oficial,
            }
            for p in projetos_selecionados
        ],
        "trechos_acervo": [
            {
                "codigo_documento": f.codigo_documento,
                "titulo": f.titulo,
                "url_origem": f.url_origem,
                "secao": e.secao_hierarquia,
                "pagina": e.pagina,
                "conteudo": e.conteudo_texto[:600],
            }
            for _, e, f in trechos_ranqueados[:limite_trechos]
        ],
        "dres_relacionadas": dres_locais,
        "escolas_relacionadas": escolas_locais,
    }
