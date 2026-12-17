"""Catálogo de serviços e metadados de domínio da SEDUC-MT."""

import unicodedata
from datetime import datetime
from zoneinfo import ZoneInfo

from backend.dominio.seduc import CodigoServico
from backend.esquemas.solicitacao import SituacaoSolicitacao

TZ = ZoneInfo("America/Cuiaba")

_STATUS_LABELS = {
    "recebida": "Recebida",
    "em_processamento": "Em processamento",
    "aguardando_revisao": "Aguardando revisão",
    "aguardando_complementacao": "Aguardando complementação",
    "aprovada": "Aprovada",
    "reprovada": "Reprovada",
    "respondida": "Respondida",
    "em_correcao": "Em correção",
    "erro_processamento": "Erro de processamento",
}
STATUS = {status.value: _STATUS_LABELS[status.value] for status in SituacaoSolicitacao}


def _field(
    key: str,
    label: str,
    kind: str = "text",
    options: list[str] | None = None,
    required: bool = True,
) -> dict[str, object]:
    result: dict[str, object] = {"key": key, "label": label, "type": kind, "required": required}
    if options:
        result["options"] = options
    return result


YEAR = _field("ano_letivo", "Ano letivo", "select", ["2027", "2026", "Outro"])
CITY = _field("municipio", "Município")
STAGE = _field(
    "etapa",
    "Etapa de ensino",
    "select",
    ["Ensino Fundamental", "Ensino Médio", "EJA Fundamental", "EJA Médio", "Não sei informar"],
)
GRADE = _field("serie", "Ano ou série", required=False)
SHIFT = _field(
    "turno",
    "Turno de preferência",
    "select",
    ["Matutino", "Vespertino", "Noturno", "Integral", "Sem preferência"],
    False,
)
SCHOOL = _field("escola", "Escola de referência", required=False)
BIRTH = _field("data_nascimento", "Data de nascimento do estudante", "date", required=False)
BASE_DOCS = [
    "Identificação do estudante (RG e CPF, conforme o caso)",
    "Identificação do responsável legal, se o estudante tiver menos de 18 anos",
    "Histórico escolar ou atestado de transferência, conforme o caso",
    "Comprovante de endereço e demais documentos previstos na Portaria 663/2026",
]

SERVICES: list[dict[str, object]] = [
    {
        "id": "SED01",
        "title": "Matrícula escolar",
        "short": "Matrícula",
        "icon": "school",
        "group": "Matrículas",
        "description": "Orientações e etapas para ingressar em uma escola estadual.",
        "fields": [
            YEAR,
            CITY,
            SCHOOL,
            STAGE,
            GRADE,
            SHIFT,
            BIRTH,
            _field(
                "ingresso",
                "Situação do estudante",
                "select",
                ["Novo na rede", "Retorno aos estudos", "Vindo de outra rede", "Não sei informar"],
            ),
        ],
        "documents": BASE_DOCS,
        "guidance": (
            "A matrícula na rede estadual de Mato Grosso segue a Portaria 663/2026, com etapas "
            "de solicitação, conferência documental e confirmação na unidade escolar. Este "
            "atendimento orienta e analisa a solicitação, sem efetivar reserva automática de vaga."
        ),
        "note": "Os documentos exigidos variam por etapa e modalidade. Dúvidas gerais dispensam anexos.",
        "keywords": ["matricula", "matricular", "vaga", "ingressar"],
    },
    {
        "id": "SED02",
        "title": "Transferência escolar",
        "short": "Transferência",
        "icon": "transfer",
        "group": "Matrículas",
        "description": "Orientações para solicitar mudança de unidade escolar.",
        "fields": [
            YEAR,
            _field("escola_origem", "Escola de origem"),
            CITY,
            _field("escola_destino", "Escola de destino", required=False),
            _field("municipio_destino", "Município de destino", required=False),
            STAGE,
            GRADE,
        ],
        "documents": [
            "Histórico escolar ou atestado de transferência, se já disponível",
            "Documento de identificação e representação, conforme o caso",
        ],
        "guidance": (
            "A transferência entre escolas estaduais deve ser solicitada à escola de origem, "
            "observando a disponibilidade de vaga e a compatibilidade de etapa, ano e modalidade na "
            "unidade de destino (Portaria 663/2026 e Lei Estadual 7.338/2000)."
        ),
        "note": "Caso ainda não tenha definido a escola de destino, informe na descrição.",
        "keywords": ["transferencia", "transferir", "mudar de escola"],
    },
    {
        "id": "SED03",
        "title": "Renovação de matrícula",
        "short": "Rematrícula",
        "icon": "renew",
        "group": "Matrículas",
        "description": "Orientações sobre rematrícula e atualização cadastral.",
        "fields": [
            YEAR,
            CITY,
            _field("escola", "Escola atual"),
            GRADE,
            _field("alteracoes", "O que precisa atualizar?", required=False),
        ],
        "documents": ["Comprovantes dos dados alterados, quando solicitados pela escola"],
        "guidance": (
            "A Portaria 663/2026 regulamenta a rematrícula automática e a atualização cadastral "
            "na unidade escolar ao término do ano letivo. A confirmação oficial ocorre na escola."
        ),
        "note": "A confirmação da rematrícula é efetivada pela secretaria da escola atual.",
        "keywords": ["renovacao", "renovar", "rematricula"],
    },
    {
        "id": "SED04",
        "title": "Histórico escolar",
        "short": "Histórico",
        "icon": "document",
        "group": "Documentos",
        "description": "Como solicitar seu registro de vida escolar.",
        "fields": [
            CITY,
            _field("escola", "Escola onde estudou"),
            _field("periodo", "Período aproximado em que estudou"),
            STAGE,
            _field(
                "situacao_escola",
                "Situação da escola",
                "select",
                ["Em funcionamento", "Escola extinta", "Não sei informar"],
            ),
        ],
        "documents": [
            "Documento de identificação do estudante ou responsável",
            "Procuração, quando o pedido for feito por um representante",
        ],
        "guidance": (
            "O histórico escolar deve ser solicitado na escola em que o estudante esteve "
            "matriculado. Para escolas extintas, a equipe verifica o setor de documentação "
            "responsável pelo município."
        ),
        "note": "Não é necessário anexar cópia prévia do histórico para abrir o atendimento.",
        "keywords": ["historico", "notas", "vida escolar"],
    },
    {
        "id": "SED05",
        "title": "Certificado de conclusão",
        "short": "Certificado",
        "icon": "award",
        "group": "Documentos",
        "description": "Orientações para emissão do certificado de conclusão.",
        "fields": [
            _field(
                "via",
                "Forma de conclusão",
                "select",
                ["Ensino regular", "EJA", "ENCCEJA / outro exame", "Não sei informar"],
            ),
            CITY,
            _field("escola", "Escola ou instituição", required=False),
            _field("ano_conclusao", "Ano de conclusão ou do exame"),
            _field(
                "tipo_pedido",
                "O que você precisa?",
                "select",
                ["Primeira emissão", "Segunda via", "Orientação"],
            ),
        ],
        "documents": [
            "Documento de identificação",
            "Resultado e código de validação do exame, no caso do Encceja ou de exame equivalente",
        ],
        "guidance": (
            "O encaminhamento para emissão do certificado depende da forma de conclusão "
            "(escola regular, EJA, escola extinta ou exame de certificação como o ENCCEJA)."
        ),
        "note": "Certificação por exame e emissão por escola regular seguem fluxos distintos.",
        "keywords": ["certificado", "conclusao", "encceja", "diploma"],
    },
    {
        "id": "SED06",
        "title": "Declaração escolar",
        "short": "Declaração",
        "icon": "file",
        "group": "Documentos",
        "description": "Orientações sobre declarações e atestados escolares.",
        "fields": [
            _field(
                "tipo_declaracao",
                "Tipo de declaração",
                "select",
                ["Matrícula", "Frequência", "Escolaridade", "Proficiência", "Outra / não sei"],
            ),
            CITY,
            _field("escola", "Escola ou instituição"),
            _field("periodo", "Ano ou período"),
            _field("finalidade", "Finalidade do documento", required=False),
        ],
        "documents": ["Identificação e representação, conforme o tipo de declaração"],
        "guidance": (
            "Atestados de matrícula ou de frequência são solicitados à unidade escolar, enquanto "
            "declarações de proficiência de exames seguem o fluxo do setor de certificação."
        ),
        "note": "Informe o tipo de declaração e a unidade escolar para agilizar o encaminhamento.",
        "keywords": ["declaracao", "atestado", "frequencia", "proficiencia"],
    },
    {
        "id": "SED07",
        "title": "Localização de escolas",
        "short": "Escolas",
        "icon": "pin",
        "group": "Orientações",
        "description": "Consulte escolas estaduais por município e etapa de ensino.",
        "fields": [CITY, STAGE, _field("bairro", "Bairro", required=False)],
        "documents": [],
        "guidance": (
            "Consulte as escolas estaduais cadastradas por município e etapa de ensino na área "
            "de busca de escolas. A oferta cadastrada não confirma disponibilidade imediata de vaga."
        ),
        "note": "A consulta de escolas está disponível diretamente sem necessidade de anexos.",
        "keywords": ["localizacao", "onde fica", "encontrar escola", "escolas perto"],
    },
    {
        "id": "SED08",
        "title": "Educação de Jovens e Adultos",
        "short": "EJA",
        "icon": "book",
        "group": "Orientações",
        "description": "Orientações para ingresso na EJA ou exames de certificação.",
        "fields": [
            _field(
                "objetivo",
                "Qual é seu objetivo?",
                "select",
                ["Estudar na EJA", "Orientação sobre exame de certificação"],
            ),
            CITY,
            STAGE,
            BIRTH,
            _field("ultima_etapa", "Última etapa cursada", required=False),
            SCHOOL,
            SHIFT,
        ],
        "documents": [
            "Documentação de ingresso conforme etapa e idade (Decreto 723/2020 e Portaria 663/2026)",
            "Para exame de certificação, seguir o procedimento específico",
        ],
        "guidance": (
            "O ingresso na EJA observa os requisitos de idade e documentação previstos no Decreto "
            "723/2020 e na Portaria 663/2026. Matrícula em EJA e exame de certificação seguem "
            "procedimentos distintos."
        ),
        "note": "A oferta de turmas e turnos da EJA deve ser confirmada junto à unidade escolar.",
        "keywords": ["eja", "adultos", "retomar", "supletivo"],
    },
    {
        "id": "SED09",
        "title": "Educação Especial",
        "short": "Educação Especial",
        "icon": "heart",
        "group": "Orientações",
        "description": "Orientações sobre atendimento educacional especializado e inclusão.",
        "fields": [
            _field(
                "tipo_apoio",
                "Tipo de orientação",
                "select",
                [
                    "Matrícula",
                    "Atendimento educacional especializado",
                    "Classe hospitalar / domiciliar",
                    "Dúvida geral / outro apoio",
                ],
            ),
            CITY,
            SCHOOL,
            STAGE,
            _field("apoio", "Apoio que deseja solicitar", required=False),
        ],
        "documents": ["Anexos apenas quando necessários ao procedimento específico"],
        "guidance": (
            "A Portaria 663/2026 assegura o atendimento a estudantes PAEDE e estabelece as "
            "alternativas de comprovação quando aplicáveis. Não é obrigatório anexar laudo para "
            "solicitar orientação inicial."
        ),
        "note": "Descreva a necessidade de apoio e inclua dados de saúde apenas quando necessários.",
        "keywords": ["especial", "aee", "inclusao", "deficiencia", "apoio", "autismo"],
    },
    {
        "id": "SED10",
        "title": "Documentação para matrícula",
        "short": "Conferir documentos",
        "icon": "checklist",
        "group": "Documentos",
        "description": "Conferência da lista de documentos para matrícula.",
        "fields": [
            YEAR,
            CITY,
            STAGE,
            GRADE,
            BIRTH,
            _field(
                "situacao",
                "Situação do estudante",
                "select",
                ["Novo ingresso", "Transferência", "Continuidade", "Não sei informar"],
            ),
        ],
        "documents": BASE_DOCS,
        "guidance": (
            "A lista de documentos para matrícula consta no art. 5º da Portaria 663/2026, com itens "
            "condicionais conforme a etapa e a situação do estudante. A conferência oficial é "
            "concluída pela escola."
        ),
        "note": "Os arquivos enviados passam por validação técnica, extração e revisão humana.",
        "keywords": ["documentacao", "documentos", "comprovante", "checklist"],
    },
]


def now() -> str:
    return datetime.now(TZ).isoformat(timespec="seconds")


def service_for(identifier: str) -> dict[str, object] | None:
    try:
        codigo = CodigoServico(identifier).value
    except ValueError:
        return None
    return next((s for s in SERVICES if s["id"] == codigo), None)


def normalize(value: object) -> str:
    return "".join(
        c for c in unicodedata.normalize("NFKD", str(value).lower()) if not unicodedata.combining(c)
    )


def revisar_texto_catalogado(texto: str, referencia: str) -> str:
    """Aplica a grafia revisada a registros antigos que têm o mesmo texto."""
    if normalize(texto.replace("nº ", "n ")) == normalize(referencia.replace("nº ", "n ")):
        return referencia
    return texto
