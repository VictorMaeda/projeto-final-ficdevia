# codigos basicos dos servicos da seduc-mt
from enum import StrEnum


class CodigoServico(StrEnum):
    SED01 = "SED01"
    SED02 = "SED02"
    SED03 = "SED03"
    SED04 = "SED04"
    SED05 = "SED05"
    SED06 = "SED06"
    SED07 = "SED07"
    SED08 = "SED08"
    SED09 = "SED09"
    SED10 = "SED10"
    OUTROS = "OUTROS"


CATALOGO_SERVICOS_SEDUC: list[dict[str, str]] = [
    {
        "codigo": "SED01",
        "nome": "Matrícula escolar",
        "descricao": "Solicitação de matrícula em escola da rede estadual de Mato Grosso.",
        "publico_alvo": "Estudantes e responsáveis legais",
    },
    {
        "codigo": "SED02",
        "nome": "Transferência escolar",
        "descricao": "Transferência entre unidades escolares da rede estadual.",
        "publico_alvo": "Estudantes e responsáveis legais",
    },
    {
        "codigo": "SED03",
        "nome": "Renovação de matrícula",
        "descricao": "Rematrícula de estudante já vinculado à rede estadual.",
        "publico_alvo": "Estudantes e responsáveis legais",
    },
    {
        "codigo": "SED04",
        "nome": "Histórico escolar",
        "descricao": "Emissão e orientação para obtenção de histórico escolar.",
        "publico_alvo": "Estudantes, egressos e responsáveis",
    },
    {
        "codigo": "SED05",
        "nome": "Certificado de conclusão",
        "descricao": "Obtenção de certificado de conclusão do ensino médio ou EJA.",
        "publico_alvo": "Estudantes e egressos",
    },
    {
        "codigo": "SED06",
        "nome": "Declaração escolar",
        "descricao": "Solicitação de declaração de escolaridade ou frequência.",
        "publico_alvo": "Estudantes e responsáveis legais",
    },
    {
        "codigo": "SED07",
        "nome": "Localização de escolas",
        "descricao": "Consulta de escolas estaduais por município e etapa ofertada.",
        "publico_alvo": "Cidadãos em geral",
    },
    {
        "codigo": "SED08",
        "nome": "Educação de Jovens e Adultos (EJA)",
        "descricao": "Requisitos, unidades aplicadoras/certificadoras e ingresso na EJA.",
        "publico_alvo": "Jovens e adultos",
    },
    {
        "codigo": "SED09",
        "nome": "Educação Especial",
        "descricao": "Orientação sobre Atendimento Educacional Especializado (AEE).",
        "publico_alvo": "Estudantes e responsáveis legais",
    },
    {
        "codigo": "SED10",
        "nome": "Documentação para matrícula",
        "descricao": "Conferência de requisitos e documentos exigidos para matrícula.",
        "publico_alvo": "Estudantes e responsáveis legais",
    },
]
