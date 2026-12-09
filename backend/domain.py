"""Configuração de domínio independente do servidor e dos bancos futuros."""

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
import unicodedata

from engenharia_dados.dominio.seduc import CodigoServico
from engenharia_dados.esquemas.dicionario_resposta import DicionarioResposta
from engenharia_dados.esquemas.solicitacao import SituacaoSolicitacao

from .integracao_dados import sincronizar_dicionario

TZ = ZoneInfo("America/Cuiaba")
REFERENCE_DATE = "2026-12-09"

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

SOURCES = [
    {"id": "DOC01", "title": "Carta de Serviços da SEDUC", "file": "DOC01-Carta-de-servicos.pdf", "kind": "Carta de serviços", "note": "Contém referências de anos anteriores; conferir o procedimento aplicável."},
    {"id": "DOC02", "title": "Lei estadual 7.338/2000", "file": "DOC02-Lei-7338.pdf", "kind": "Lei", "note": "Prazo de expedição de transferência escolar na cópia fornecida."},
    {"id": "DOC03", "title": "Decreto estadual 723/2020", "file": "DOC03-Decreto-723.pdf", "kind": "Decreto", "note": "Regras de matrícula e formação de turmas; verificar alterações."},
    {"id": "DOC04", "title": "Portaria 663/2026 · Matrícula 2027", "file": "DOC04-Portaria-663.pdf", "kind": "Portaria", "note": "Cópia digitalizada. Regras e cronograma para o ano letivo de 2027."},
    {"id": "DOC05", "title": "Instrução Normativa 006/2022", "file": "DOC05-Instrucao-normativa-006.pdf", "kind": "Instrução normativa", "note": "Alimentação escolar e prestação de contas. Não define o checklist de matrícula."},
    {"id": "DOC06", "title": "Manual Matrícula Web 2024", "file": "DOC06-Manual-matricula-2024.pdf", "kind": "Manual", "note": "Referência de interface de 2024; não determina o calendário de 2027."},
    {"id": "DOC07", "title": "Cartilha de prevenção da violência", "file": "DOC07-Cartilha-prevencao.pdf", "kind": "Cartilha", "note": "Orientações de prevenção e busca de ajuda na escola; uso contextual."},
    {"id": "DOC08", "title": "Requerimento padrão", "file": "DOC08-Requerimento-padrao.docx", "kind": "Formulário", "note": "Modelo genérico. Seus campos não são obrigatórios para todos os serviços educacionais."},
    {"id": "DOC09", "title": "Perguntas frequentes da Ouvidoria", "file": "DOC09-Perguntas-frequentes.html", "kind": "Perguntas frequentes", "note": "Orientações de encaminhamento; confirmar os contatos antes de uso real."},
    {"id": "DOC10", "title": "Plano de Trabalho Anual 2026", "file": "DOC10-PTA-2026.pdf", "kind": "Planejamento", "note": "Despesas e planejamento institucional. Não representa os indicadores calculados pelo portal."},
    {"id": "DOC11", "title": "Cronograma de matrícula 2027", "file": "DOC11-Cronograma-matricula-2027.html", "kind": "Cronograma", "note": "Conferir as condições na portaria integral."},
    {"id": "DOC12", "title": "Microdados do Censo Escolar 2025", "file": "DOC12-Microdados-2025.html", "kind": "Base de referência", "note": "Página com links para download. A base real ainda não foi integrada."},
    {"id": "DOC13", "title": "Relatório Anual de Gestão 2024", "file": "DOC13-RAG-2024.pdf", "kind": "Relatório de gestão", "note": "Referência institucional de gestão. A sigla RAG neste título significa Relatório Anual de Gestão."},
    {"id": "DOC14", "title": "Censo da Educação Básica MT 2020", "file": "DOC14-Censo-MT-2020.pdf", "kind": "Relatório estatístico", "note": "Dados históricos. Não comprovam vagas ou oferta atual de cada escola."},
    {"id": "DOC15", "title": "Unidades regionais da SEDUC", "file": "DOC15-Unidades-regionais.pdf", "kind": "Unidades de atendimento", "note": "Relação de unidades regionais; não equivale a um cadastro completo de escolas."},
    {"id": "DOC16", "title": "Edital 06/2026 · Bolsa Interiorização", "file": "DOC16-Edital-06-2026.pdf", "kind": "Edital", "note": "Seleção específica de bolsas. Não deve ser confundida com seleção ou matrícula de estudantes."},
]


def field(key, label, kind="text", options=None, required=True):
    result = {"key": key, "label": label, "type": kind, "required": required}
    if options:
        result["options"] = options
    return result


YEAR = field("ano_letivo", "Ano letivo", "select", ["2027", "2026", "Outro"])
CITY = field("municipio", "Município")
STAGE = field("etapa", "Etapa de ensino", "select", ["Ensino Fundamental", "Ensino Médio", "EJA Fundamental", "EJA Médio", "Não sei informar"])
GRADE = field("serie", "Ano / série", required=False)
SHIFT = field("turno", "Turno de preferência", "select", ["Matutino", "Vespertino", "Noturno", "Integral", "Sem preferência"], False)
SCHOOL = field("escola", "Escola de referência", required=False)
BIRTH = field("data_nascimento", "Data de nascimento do estudante", "date", required=False)
BASE_DOCS = ["Identificação do estudante, conforme o caso", "Identificação do responsável, quando aplicável", "Histórico ou atestado de transferência, conforme o caso", "Comprovante de endereço e demais itens do procedimento"]

SERVICES = [
    {"id": "SED01", "title": "Matrícula escolar", "short": "Matrícula", "icon": "school", "group": "Matrículas", "description": "Entenda as etapas para ingressar em uma escola estadual.",
     "fields": [YEAR, CITY, SCHOOL, STAGE, GRADE, SHIFT, BIRTH, field("ingresso", "Situação do estudante", "select", ["Novo na rede", "Retorno aos estudos", "Vindo de outra rede", "Não sei informar"])],
     "documents": BASE_DOCS, "sources": ["DOC04", "DOC01", "DOC06"],
     "guidance": "Para matrícula em 2027, consulte o procedimento da Portaria 663/2026. O canal depende da unidade e da modalidade; há etapas de solicitação, conferência e confirmação. A escola verifica os documentos e efetiva a matrícula no sistema oficial. Este atendimento não reserva uma vaga.",
     "note": "Documentos e condições variam por etapa. É possível abrir uma dúvida sem enviar documentos pessoais.", "keywords": ["matricula", "matricular", "vaga", "ingressar"]},
    {"id": "SED02", "title": "Transferência escolar", "short": "Transferência", "icon": "transfer", "group": "Matrículas", "description": "Saiba como solicitar a mudança de unidade escolar.",
     "fields": [YEAR, field("escola_origem", "Escola de origem"), CITY, field("escola_destino", "Escola de destino", required=False), field("municipio_destino", "Município de destino", required=False), STAGE, GRADE],
     "documents": ["Histórico ou atestado, se já disponível", "Identificação e representação, conforme o procedimento"], "sources": ["DOC04", "DOC02"],
     "guidance": "A Portaria 663/2026 descreve a solicitação de transferência à escola de origem e a necessidade de vaga e compatibilidade de etapa, ano e modalidade no destino. A disponibilidade precisa ser confirmada pela unidade competente. O atendimento prepara a orientação; a escola realiza a transferência oficial.",
     "note": "Ainda não escolheu o destino? Informe isso na descrição para receber orientação.", "keywords": ["transferencia", "transferir", "mudar de escola"]},
    {"id": "SED03", "title": "Renovação de matrícula", "short": "Rematrícula", "icon": "renew", "group": "Matrículas", "description": "Acompanhe orientações sobre continuidade e atualização cadastral.",
     "fields": [YEAR, CITY, field("escola", "Escola atual"), GRADE, field("alteracoes", "O que precisa atualizar?", required=False)],
     "documents": ["Comprovantes dos dados alterados, quando solicitados pela escola"], "sources": ["DOC04", "DOC01"],
     "guidance": "A Portaria 663/2026 descreve a rematrícula automática e a dependência do resultado final do ano letivo. A confirmação envolve atualização dos dados na unidade escolar. Continuidade na mesma escola, transferência e retorno após abandono são situações diferentes e precisam do encaminhamento correspondente.",
     "note": "A confirmação da rematrícula é feita pela unidade escolar.", "keywords": ["renovacao", "renovar", "rematricula"]},
    {"id": "SED04", "title": "Histórico escolar", "short": "Histórico", "icon": "document", "group": "Documentos", "description": "Encontre orientação para solicitar seu registro de vida escolar.",
     "fields": [CITY, field("escola", "Escola onde estudou"), field("periodo", "Período aproximado em que estudou"), STAGE, field("situacao_escola", "Situação da escola", "select", ["Em funcionamento", "Escola extinta", "Não sei informar"])],
     "documents": ["Identificação do estudante ou responsável, conforme o caso", "Procuração quando o procedimento exigir representação"], "sources": ["DOC01", "DOC09"],
     "guidance": "A Carta de Serviços orienta solicitar o histórico na escola em que o estudante esteve matriculado, com identificação e representação quando aplicáveis. Para escola extinta, é necessário confirmar o setor de documentação responsável pelo município. As cópias do acervo apresentam contatos de períodos diferentes; esse encaminhamento precisa de conferência humana.",
     "note": "Você não precisa ter uma cópia do histórico para pedir orientação sobre sua emissão.", "keywords": ["historico", "notas", "vida escolar"]},
    {"id": "SED05", "title": "Certificado de conclusão", "short": "Certificado", "icon": "award", "group": "Documentos", "description": "Veja o caminho para solicitar o documento de conclusão.",
     "fields": [field("via", "Forma de conclusão", "select", ["Ensino regular", "EJA", "ENCCEJA / outro exame", "Não sei informar"]), CITY, field("escola", "Escola ou instituição", required=False), field("ano_conclusao", "Ano de conclusão ou do exame"), field("tipo_pedido", "O que você precisa?", "select", ["Primeira emissão", "Segunda via", "Orientação"])],
     "documents": ["Identificação, conforme o procedimento", "Resultado e código de validação do exame, quando aplicável"], "sources": ["DOC09"],
     "guidance": "O item 27 das perguntas frequentes distingue certificados de escola regular, exames de certificação e escolas extintas. Para exames, há orientações sobre identificação, ano e comprovante com código de validação no caso correspondente. O checklist e o setor responsável devem seguir a via de certificação informada.",
     "note": "Certificação de exame e emissão por escola regular têm procedimentos diferentes.", "keywords": ["certificado", "conclusao", "encceja", "diploma"]},
    {"id": "SED06", "title": "Declaração escolar", "short": "Declaração", "icon": "file", "group": "Documentos", "description": "Receba orientação sobre declarações e atestados escolares.",
     "fields": [field("tipo_declaracao", "Tipo de declaração", "select", ["Matrícula", "Frequência", "Escolaridade", "Proficiência", "Outra / não sei"]), CITY, field("escola", "Escola ou instituição"), field("periodo", "Ano ou período"), field("finalidade", "Finalidade do documento", required=False)],
     "documents": ["Identificação e representação somente conforme o procedimento específico"], "sources": ["DOC09"],
     "guidance": "As perguntas frequentes relacionam atestados de matrícula e frequência e descrevem declaração de proficiência de exames. São procedimentos distintos. O acervo ainda não detalha um checklist universal: informe o tipo de declaração e a escola para encaminhamento à equipe responsável.",
     "note": "O procedimento detalhado de cada tipo de declaração ainda precisa ser complementado no acervo.", "keywords": ["declaracao", "atestado", "frequencia", "proficiencia"]},
    {"id": "SED07", "title": "Localização de escolas", "short": "Escolas", "icon": "pin", "group": "Orientações", "description": "Consulte unidades por município e etapa de ensino.",
     "fields": [CITY, STAGE, field("bairro", "Bairro", required=False)], "documents": [], "sources": ["DOC12", "DOC15"],
     "guidance": "A busca desta prévia contém escolas fictícias para demonstrar os filtros. O acervo contém referências de unidades regionais e links para microdados; a base real de escolas ainda precisa ser obtida e validada. Uma oferta de ensino cadastrada não confirma disponibilidade de vaga.",
     "note": "A busca demonstrativa está disponível sem identificação pessoal.", "keywords": ["localizacao", "onde fica", "encontrar escola", "escolas perto"]},
    {"id": "SED08", "title": "Educação de Jovens e Adultos", "short": "EJA", "icon": "book", "group": "Orientações", "description": "Conheça orientações para retomar os estudos ou buscar certificação.",
     "fields": [field("objetivo", "Qual é seu objetivo?", "select", ["Estudar na EJA", "Orientação sobre exame de certificação"]), CITY, STAGE, BIRTH, field("ultima_etapa", "Última etapa cursada", required=False), SCHOOL, SHIFT],
     "documents": ["Documentação de ingresso conforme a etapa e as condições aplicáveis", "Para certificação por exame, seguir o procedimento correspondente"], "sources": ["DOC01", "DOC03", "DOC04", "DOC09"],
     "guidance": "Matrícula em EJA e exame de certificação são caminhos distintos. A Carta de Serviços descreve o ingresso e a documentação da EJA; as perguntas frequentes tratam também de exames. A equipe deve confirmar a regra de ingresso aplicável à etapa, ao ano e ao caso antes de apresentar uma decisão.",
     "note": "A oferta de EJA e o turno precisam ser confirmados na unidade escolar.", "keywords": ["eja", "adultos", "retomar", "supletivo"]},
    {"id": "SED09", "title": "Educação Especial", "short": "Educação Especial", "icon": "heart", "group": "Orientações", "description": "Solicite orientação sobre inclusão e apoio educacional.",
     "fields": [field("tipo_apoio", "Tipo de orientação", "select", ["Matrícula", "Atendimento educacional especializado", "Classe hospitalar / domiciliar", "Dúvida geral / outro apoio"]), CITY, SCHOOL, STAGE, field("apoio", "Apoio que deseja solicitar", required=False)],
     "documents": ["Anexos apenas quando necessários ao procedimento específico"], "sources": ["DOC04", "DOC01"],
     "guidance": "Informe qual apoio procura para que a equipe identifique o procedimento adequado. A Portaria 663/2026 contém orientações sobre matrícula de estudantes PAEDE e alternativas de comprovação. O atendimento hospitalar/domiciliar descrito na Carta é um caso específico; suas exigências não se aplicam automaticamente a toda Educação Especial. Não é preciso anexar laudo para fazer uma pergunta.",
     "note": "Descreva a necessidade de apoio. Evite incluir informações de saúde que não sejam necessárias ao atendimento.", "keywords": ["especial", "aee", "inclusao", "deficiencia", "apoio", "autismo"]},
    {"id": "SED10", "title": "Documentação para matrícula", "short": "Conferir documentos", "icon": "checklist", "group": "Documentos", "description": "Entenda os itens do checklist e peça uma conferência.",
     "fields": [YEAR, CITY, STAGE, GRADE, BIRTH, field("situacao", "Situação do estudante", "select", ["Novo ingresso", "Transferência", "Continuidade", "Não sei informar"])],
     "documents": BASE_DOCS, "sources": ["DOC04"],
     "guidance": "O checklist de 2027 está no art. 5 da Portaria 663/2026 e contém itens condicionais. Os arts. 27 e 28 descrevem complementação e conferência pela escola. A equipe deve avaliar a aplicabilidade de cada item. Nesta prévia, os arquivos são recebidos e preservados; sua legibilidade, extração e autenticidade não são verificadas automaticamente.",
     "note": "Envie apenas documentos fictícios nesta demonstração. Arquivo recebido não significa documento validado.", "keywords": ["documentacao", "documentos", "comprovante", "checklist"]},
]

USERS = [
    {"id": "ana", "name": "Ana Oliveira", "email": "ana@demo.local", "role": "cidadao", "label": "Cidadão", "initials": "AO"},
    {"id": "bruno", "name": "Bruno Santos", "email": "bruno@demo.local", "role": "cidadao", "label": "Outro cidadão", "initials": "BS"},
    {"id": "clara", "name": "Clara Mendes", "email": "revisor@demo.local", "role": "revisor", "label": "Revisor", "initials": "CM"},
    {"id": "rafael", "name": "Rafael Costa", "email": "gestor@demo.local", "role": "gestor", "label": "Gestor", "initials": "RC"},
    {"id": "admin", "name": "Equipe técnica", "email": "admin@demo.local", "role": "admin", "label": "Administrador técnico", "initials": "ET"},
]

SCHOOLS = [
    {"id": "E01", "name": "Escola Demonstração Ipê", "city": "Cuiabá", "district": "Centro", "stages": ["Ensino Fundamental", "Ensino Médio"], "shifts": ["Matutino", "Vespertino"], "address": "Endereço fictício · unidade para demonstração"},
    {"id": "E02", "name": "Escola Demonstração Cerrado", "city": "Cuiabá", "district": "Jardim das Flores", "stages": ["Ensino Médio", "EJA Médio"], "shifts": ["Matutino", "Noturno"], "address": "Endereço fictício · unidade para demonstração"},
    {"id": "E03", "name": "Escola Demonstração Horizonte", "city": "Várzea Grande", "district": "Centro", "stages": ["Ensino Fundamental", "EJA Fundamental"], "shifts": ["Vespertino", "Noturno"], "address": "Endereço fictício · unidade para demonstração"},
    {"id": "E04", "name": "Escola Demonstração Araguaia", "city": "Rondonópolis", "district": "Centro", "stages": ["Ensino Fundamental", "Ensino Médio"], "shifts": ["Integral"], "address": "Endereço fictício · unidade para demonstração"},
    {"id": "E05", "name": "Escola Demonstração Sabiá", "city": "Sinop", "district": "Jardim das Flores", "stages": ["Ensino Médio", "EJA Médio"], "shifts": ["Matutino", "Noturno"], "address": "Endereço fictício · unidade para demonstração"},
    {"id": "E06", "name": "Escola Demonstração Pantanal", "city": "Cáceres", "district": "Centro", "stages": ["Ensino Fundamental", "Ensino Médio"], "shifts": ["Matutino", "Vespertino"], "address": "Endereço fictício · unidade para demonstração"},
]


def now():
    return datetime.now(TZ).isoformat(timespec="seconds")


def service_for(identifier):
    try:
        identifier = CodigoServico(identifier).value
    except ValueError:
        return None
    return next((s for s in SERVICES if s["id"] == identifier), None)


def sources_for(service):
    return [dict(s, url="/documentos/" + s["file"]) for s in SOURCES if s["id"] in service["sources"]]


def normalize(value):
    return "".join(c for c in unicodedata.normalize("NFKD", str(value).lower()) if not unicodedata.combining(c))


def make_analysis(record):
    service = service_for(record["service_id"])
    pending = []
    if record["purpose"] == "Conferência de documentos" and not record["attachments"]:
        pending.append("Envie os documentos fictícios que deseja submeter à conferência da equipe.")
    analysis = DicionarioResposta(
        protocolo=record["protocol"],
        categoria=CodigoServico(record["service_id"]),
        versao=record["version"],
        situacao=SituacaoSolicitacao.AGUARDANDO_REVISAO,
        dados_extraidos=record["fields"],
        verificacoes=[
            {"descricao": "Dados preenchidos no formulário recebidos.", "origem": "formulario"},
            {"descricao": "Extração, OCR e transcrição ainda serão integrados.", "origem": "demonstracao", "executada": False},
        ],
        pendencias=pending,
        resultado_proposto="Encaminhar orientação para revisão humana",
        minuta_resposta=f"Olá, {record['requester_name'].split()[0]}.\n\n{service['guidance']}\n\nSeu atendimento é identificado pelo protocolo {record['protocol']}. Se precisar complementar informações, utilize a área do pedido.",
        fontes=sources_for(service),
        observacoes_internas=["Análise demonstrativa a partir do formulário; arquivos não extraídos."],
    )
    return {**analysis.model_dump(mode="json"), "mode": "demonstracao"}


def seed_data():
    base = datetime.fromisoformat(REFERENCE_DATE + "T14:00:00-04:00")
    names = ["Lucas Oliveira", "Mariana Oliveira", "Pedro Santos", "Júlia Santos"]
    states = ["respondida", "aguardando_revisao", "respondida", "aguardando_complementacao", "respondida", "aguardando_revisao", "em_correcao", "erro_processamento", "em_processamento"]
    records = []
    for i in range(36):
        service = SERVICES[i % 10]
        user = USERS[0] if i % 4 else USERS[1]
        created = base - timedelta(days=(35 - i) % 27, hours=i % 8)
        updated = min(base, created + timedelta(hours=2 + i % 18))
        status = states[i % len(states)]
        fields = {f["key"]: (f.get("options", ["Informado na simulação"])[0]) for f in service["fields"]}
        fields.update(municipio=["Cuiabá", "Várzea Grande", "Sinop", "Rondonópolis"][i % 4], escola="Escola Demonstração Ipê")
        if "data_nascimento" in fields:
            fields["data_nascimento"] = "2008-06-10"
        record = {
            "id": f"demo-{i + 1:03}", "protocol": f"SEDUC-2026-{i + 1:04}", "owner_id": user["id"],
            "requester_name": user["name"], "service_id": service["id"], "purpose": "Orientação",
            "student": names[i % len(names)], "relationship": "Responsável", "description": f"Gostaria de receber orientação sobre {service['title'].lower()} e conhecer as etapas e documentos aplicáveis ao meu caso.",
            "fields": fields, "attachments": [], "status": status, "created_at": created.isoformat(), "updated_at": updated.isoformat(),
            "version": 1, "response": None, "pending": [], "reviews": [], "rating": None, "escalated": i % 5 == 0,
            "history": [{"at": created.isoformat(), "label": "Solicitação recebida", "actor": user["name"]}],
        }
        record["analysis"] = make_analysis(record)
        record["history"].append({"at": updated.isoformat(), "label": STATUS[status], "actor": "Equipe de demonstração"})
        if status == "respondida":
            record["response"] = {"text": record["analysis"]["minuta_resposta"], "approved_by": "Clara Mendes", "approved_at": updated.isoformat(), "version": 1, "sources": sources_for(service)}
            record["responded_at"] = updated.isoformat()
            record["reviews"] = [{"decision": "aprovar", "by": "Clara Mendes", "at": updated.isoformat(), "version": 1, "reason": "Exemplo fictício revisado."}]
            record["rating"] = [4, 5, 5][i % 3]
        if status == "aguardando_complementacao":
            record["pending"] = ["Informe a escola e o período a que seu pedido se refere para que a equipe possa orientar o encaminhamento."]
        sincronizar_dicionario(record)
        records.append(record)
    return {"schema_version": 1, "requests": records, "reports": [], "audit": [], "next_protocol": 37}
