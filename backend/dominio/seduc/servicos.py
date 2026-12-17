# codigos basicos dos servicos da seduc-mt
from difflib import get_close_matches
from enum import StrEnum
import re
import unicodedata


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

# Sinônimos, expressões equivalentes e variações populares mapeadas para cada serviço oficial.
SINONIMOS_SERVICOS_SEDUC: dict[str, tuple[str, ...]] = {
    "SED01": (
        "matricula escolar", "matricula", "matricular", "inscricao escolar", "vaga escolar",
        "novo ingresso", "matricular filho", "matricular estudante",
    ),
    "SED02": (
        "transferencia escolar", "transferencia", "transferir", "mudanca de escola",
        "mudar de escola", "troca de escola", "trocar de escola", "remanejamento",
    ),
    "SED03": (
        "renovacao de matricula", "renovacao", "rematricula", "renovar matricula",
        "renovar vaga", "confirmacao de matricula", "continuar na escola",
    ),
    "SED04": (
        "historico escolar", "historico", "boletim escolar", "boletim",
        "ficha individual", "notas escolares", "segunda via do historico", "2 via historico",
    ),
    "SED05": (
        "certificado de conclusao", "certificado", "conclusao", "diploma",
        "atestado de conclusao", "certidao de conclusao", "declaracao de conclusao",
        "concluiu ensino medio", "terminei o ensino medio", "egresso",
    ),
    "SED06": (
        "declaracao escolar", "declaracao de escolaridade", "declaracao de matricula",
        "declaracao de frequencia", "atestado de escolaridade", "atestado de matricula",
        "atestado de frequencia", "comprovante de matricula", "comprovante escolar",
    ),
    "SED07": (
        "localizacao de escolas", "encontrar escola", "onde fica a escola",
        "escolas estaduais", "endereco da escola", "unidades escolares", "mapa de escolas",
    ),
    "SED08": (
        "educacao de jovens e adultos", "eja", "supletivo", "ceja",
        "encceja", "enceja", "provao", "certificacao eja",
    ),
    "SED09": (
        "educacao especial", "aee", "atendimento educacional especializado",
        "pcd", "deficiencia", "autismo", "tea", "sala de recursos", "inclusao escolar",
    ),
    "SED10": (
        "documentacao para matricula", "documentos para matricula", "lista de documentos",
        "documentos necessarios", "conferencia documental", "documentos exigidos",
    ),
}

_EXPANSAO_CANONICA_RAG: dict[str, str] = {
    item["codigo"]: item["nome"] for item in CATALOGO_SERVICOS_SEDUC
}

_STOPWORDS_BUSCA = frozenset({
    "a", "ao", "aos", "as", "com", "como", "da", "das", "de", "do", "dos", "e", "em",
    "esta", "este", "fazer", "isso", "me", "meu", "minha", "na", "nas", "no", "nos",
    "o", "onde", "os", "ou", "para", "por", "porque", "posso", "preciso", "qual",
    "quais", "quando", "que", "quero", "se", "ser", "seu", "sobre", "sua", "te", "tem",
    "ter", "um", "uma", "umas", "uns",
})


def normalizar_texto_seduc(texto: str) -> str:
    """Remove acentos e padroniza espaços/caixa para comparação lexical."""
    sem_acento = "".join(
        c for c in unicodedata.normalize("NFKD", (texto or "").lower())
        if not unicodedata.combining(c)
    )
    return " ".join(re.findall(r"[a-z0-9]+", sem_acento))


def _construir_vocabulario() -> set[str]:
    vocab: set[str] = set()
    for item in CATALOGO_SERVICOS_SEDUC:
        for t in normalizar_texto_seduc(f"{item['nome']} {item['descricao']}").split():
            if len(t) >= 3 and t not in _STOPWORDS_BUSCA:
                vocab.add(t)
    for frases in SINONIMOS_SERVICOS_SEDUC.values():
        for frase in frases:
            for t in normalizar_texto_seduc(frase).split():
                if len(t) >= 3 and t not in _STOPWORDS_BUSCA:
                    vocab.add(t)
    return vocab


_VOCABULARIO_SEDUC: frozenset[str] = frozenset(_construir_vocabulario())

# Correções explícitas de erros comuns de digitação ou abreviações muito frequentes
_CORRECOES_FREQUENTES: dict[str, str] = {
    "conslusao": "conclusao",
    "concluso": "conclusao",
    "conclucao": "conclusao",
    "certifcado": "certificado",
    "certficado": "certificado",
    "matrcula": "matricula",
    "matriula": "matricula",
    "rematricula": "rematricula",
    "tranferencia": "transferencia",
    "trasferencia": "transferencia",
    "historco": "historico",
    "historioco": "historico",
    "declarao": "declaracao",
    "declaraco": "declaracao",
    "enceja": "encceja",
    "supletivo": "supletivo",
}


def corrigir_token_seduc(token: str) -> str:
    """Corrige erros pequenos de digitação contra o vocabulário SEDUC-MT."""
    if token in _CORRECOES_FREQUENTES:
        return _CORRECOES_FREQUENTES[token]
    if len(token) < 5 or token in _VOCABULARIO_SEDUC:
        return token
    parecidos = get_close_matches(token, _VOCABULARIO_SEDUC, n=1, cutoff=0.80)
    return parecidos[0] if parecidos else token


def texto_normalizado_corrigido(texto: str) -> str:
    """Normaliza e corrige erros leves de digitação mantendo a ordem das palavras."""
    tokens = normalizar_texto_seduc(texto).split()
    return " ".join(corrigir_token_seduc(t) for t in tokens)


def identificar_servicos_por_texto(texto: str) -> list[tuple[str, int]]:
    """Retorna códigos de serviço compatíveis com a consulta (frases e sinônimos) ordenados por relevância."""
    texto_norm = texto_normalizado_corrigido(texto)
    if not texto_norm:
        return []
    tokens = {t for t in texto_norm.split() if len(t) >= 3 and t not in _STOPWORDS_BUSCA}
    pontuacoes: list[tuple[str, int]] = []
    for codigo, frases in SINONIMOS_SERVICOS_SEDUC.items():
        score = 0
        for frase in frases:
            frase_norm = normalizar_texto_seduc(frase)
            if " " in frase_norm:
                if f" {frase_norm} " in f" {texto_norm} ":
                    score += 6
            else:
                if frase_norm in tokens:
                    score += 3
        if score > 0:
            pontuacoes.append((codigo, score))
    pontuacoes.sort(key=lambda par: (-par[1], par[0]))
    return pontuacoes


def expandir_consulta_seduc(pergunta: str) -> str:
    """Expande a consulta com termos corrigidos e nomes oficiais dos serviços equivalentes."""
    base = (pergunta or "").strip()
    if not base:
        return ""
    corrigida = texto_normalizado_corrigido(base)
    matches = identificar_servicos_por_texto(base)
    acrescimos: list[str] = []
    corrigida_tokens = set(corrigida.split())
    for token in corrigida.split():
        if token not in normalizar_texto_seduc(base).split():
            acrescimos.append(token)
    for codigo, score in matches[:2]:
        if score < 3:
            continue
        nome_oficial = _EXPANSAO_CANONICA_RAG.get(codigo, "")
        nome_norm = normalizar_texto_seduc(nome_oficial)
        if nome_oficial and not set(nome_norm.split()).issubset(corrigida_tokens):
            acrescimos.append(nome_oficial)
    if not acrescimos:
        return base
    extras = " ".join(dict.fromkeys(acrescimos))
    return f"{base} ({extras})".strip()


def termos_busca_textual_or(pergunta: str) -> str:
    """Gera consulta FTS OR flexível combinando termos relevantes corrigidos e sinônimos."""
    corrigida = texto_normalizado_corrigido(pergunta)
    tokens = [
        t for t in corrigida.split()
        if len(t) >= 3 and t not in _STOPWORDS_BUSCA
    ]
    matches = identificar_servicos_por_texto(pergunta)
    extras: list[str] = []
    for codigo, _ in matches[:2]:
        nome_norm = normalizar_texto_seduc(_EXPANSAO_CANONICA_RAG.get(codigo, ""))
        for t in nome_norm.split():
            if len(t) >= 3 and t not in _STOPWORDS_BUSCA:
                extras.append(t)
    todos = list(dict.fromkeys([*tokens, *extras]))[:10]
    return " OR ".join(todos)

