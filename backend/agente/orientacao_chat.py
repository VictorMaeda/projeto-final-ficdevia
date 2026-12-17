"""Orientações de navegação e perguntas de esclarecimento do atendimento."""

import re
from urllib.parse import urlencode

from backend.domain import normalize
from backend.dominio.seduc.servicos import identificar_servicos_por_texto
from engenharia_dados.catalogo.acervo_seduc_web import CATALOGO_ACERVO_WEB_SEDUC

from .contratos import FerramentasPortal, ResultadoAgente


_EJA = r"(?:eja|educacao de jovens e adultos)"
_PERGUNTA_GERAL_EJA = re.compile(
    rf"(?:(?:quero|gostaria de) saber (?:mais )?sobre (?:a )?|"
    rf"o que e (?:a )?|como funciona (?:a )?|me (?:fale|fala) sobre (?:a )?)?{_EJA}"
)
_PERGUNTA_DOCUMENTOS = re.compile(
    r"(?:(?:e )?(?:quais|que) (?:os )?(?:documentos|docs)(?: (?:eu )?(?:devo|preciso)"
    r"(?: (?:apresentar|levar|enviar))?| sao necessarios)?|(?:e )?(?:os )?(?:documentos|docs))"
)
_DETALHE_EJA = re.compile(
    r"(?:matricula(?: (?:no|para o) ensino (?:fundamental|medio))?|"
    r"quero me matricular|(?:exame de )?certificacao|(?:ensino )?(?:fundamental|medio))"
)
_SAUDACAO = re.compile(r"(?:(?:oi+|ola|bom dia|boa tarde|boa noite|teste|testando|tudo bem|alo) ?)+")
_VAGA_NAO_ESCOLAR = re.compile(
    r"\b(?:emprego|estagio|trabalho|concurso|professor(?:a|es)?|estacionamento|universidade|faculdade)\b"
)
_CONTEXTO_ESCOLAR = re.compile(
    r"\b(?:escolas?|escolar(?:es)?|colegios?|estudar|alun[oa]s?|filh[oa]s?|matricula|"
    r"ensino|ano|serie|fundamental|medio|eja|rede estadual)\b"
)
_ORDINAIS = "primeiro segundo terceiro quarto quinto sexto setimo oitavo nono".split()
_ANO = re.compile(r"\b([1-9]|" + "|".join(_ORDINAIS) + r")\s*(?:[oa°]\s*)?(?:ano|serie)\b")
_FONTE_VAGAS = {
    "id": "WEB_SED07_01",
    "title": "Consultar vagas na Matrícula Web",
    "url": next(f["url"] for f in CATALOGO_ACERVO_WEB_SEDUC if f["codigo"] == "WEB_SED07_01"),
}
_PERGUNTAS = {
    "servico": "Com qual serviço você precisa de ajuda? Pode ser matrícula, transferência, histórico escolar ou outro atendimento da SEDUC.",
    "documentos": "Para qual serviço você precisa dos documentos? Por exemplo, matrícula, transferência ou EJA.",
    "eja": "Você quer se matricular na EJA ou obter a certificação?",
}
_CONSULTA_SOLICITACAO_SEM_PROTOCOLO = re.compile(
    r"(?:\b(?:minhas?|meus?|ess+a|ess+e|est[ae]|da|do|a|o|nest[ae]|ness+e)\s+"
    r"(?:solicitac(?:ao|oes)|pedido(?:s)?|protocolo(?:s)?|demanda(?:s)?)\b"
    r"|\b(?:andamento|situacao|status)\s+(?:do|da|de)\s+(?:meu|minha|pedido|solicitac(?:ao|oes)|atendimento|protocolo)\b"
    r"|\b(?:meus pedidos|minhas solicitacoes|meus protocolos|andamento|complementac(?:ao|oes)|pendencia(?:s)?)\b)"
)
_COMO_ABRIR = re.compile(r"\b(?:como|quero|preciso|posso)\s+(?:abrir|fazer|solicitar|enviar|criar)\b")


def _texto_normalizado(texto: str) -> str:
    return " ".join(re.sub(r"[^a-z0-9'°]+", " ", normalize(texto)).split())


def _assunto_recente(historico: list[dict[str, str]]) -> str:
    for item in reversed(historico):
        if item.get("papel") == "usuario":
            texto = _texto_normalizado(item.get("conteudo", ""))
            if texto and not _PERGUNTA_DOCUMENTOS.fullmatch(texto):
                return texto
    return ""


def servico_explicito(mensagem: str) -> str | None:
    if re.search(rf"\b{_EJA}\b", _texto_normalizado(mensagem)):
        return "SED08"
    matches = identificar_servicos_por_texto(mensagem)
    if matches and matches[0][1] >= 3:
        return matches[0][0]
    return None


def servico_do_chat(mensagem: str, historico: list[dict[str, str]]) -> str | None:
    texto = _texto_normalizado(mensagem)
    if _DETALHE_EJA.fullmatch(texto) or _PERGUNTA_DOCUMENTOS.fullmatch(texto):
        for item in reversed(historico):
            if item.get("papel") != "usuario":
                continue
            anterior = _texto_normalizado(item["conteudo"])
            if not (_DETALHE_EJA.fullmatch(anterior) or _PERGUNTA_DOCUMENTOS.fullmatch(anterior)):
                serv_anterior = servico_explicito(anterior)
                if serv_anterior:
                    return serv_anterior
    return servico_explicito(mensagem)


def _pedido_vagas(texto: str) -> bool:
    return bool(re.search(r"\bvagas?\b", texto) and not _VAGA_NAO_ESCOLAR.search(texto) and (
        _CONTEXTO_ESCOLAR.search(texto)
        or re.fullmatch(r"(?:como consultar |consulta de |tem |ha |onde tem |quais sao as )?vagas?", texto)
    ))


def _etapa(textos: list[str]) -> tuple[str, str]:
    for texto in textos:
        if re.search(r"\beja\b", texto):
            return "Educacao de Jovens e Adultos (EJA)", "EJA"
        if re.search(r"\bmedio\b", texto):
            return "Ensino Medio", "ensino médio"
        match = _ANO.search(texto)
        if match:
            valor = match[1]
            ano = int(valor) if valor.isdigit() else _ORDINAIS.index(valor) + 1
            ciclo = "Iniciais" if ano <= 5 else "Finais"
            return f"Ensino Fundamental - Anos {ciclo}", f"{ano}º ano"
    return "", ""


def _orientar_vagas(
    texto: str, historico: list[dict[str, str]], ferramentas: FerramentasPortal,
    versao_prompt: str, *, identificado: bool = False,
) -> ResultadoAgente | None:
    if _VAGA_NAO_ESCOLAR.search(texto):
        return None
    textos = [texto]
    if not identificado and not _pedido_vagas(texto):
        # Só retoma a busca após uma orientação de vagas e uma resposta curta.
        if (not historico or historico[-1].get("papel") != "assistente"
                or historico[-1].get("assunto") != "vagas" or len(texto.split()) > 12):
            return None
        for item in reversed(historico):
            if item["papel"] == "assistente" and item.get("assunto") != "vagas":
                break
            if item["papel"] == "usuario":
                anterior = _texto_normalizado(item["conteudo"])
                textos.append(anterior)
                if _pedido_vagas(anterior):
                    break
        if not _etapa([texto])[0] and re.search(
            r"\b(?:documentos|protocolo|transferencia|historico|como|porque|qual|quais|senha)\b", texto
        ):
            return None

    etapa, serie = _etapa(textos)
    consulta = ferramentas.localizar_escolas
    resultado = consulta(textos, etapa) if consulta else None
    if len(textos) > 1 and not _etapa([texto])[0]:
        if not resultado or f" {normalize(resultado.municipio)} " not in f" {texto} ":
            return None

    fontes = [_FONTE_VAGAS]
    if not resultado and not etapa:
        resposta = ("Em qual município e para qual ano ou série você procura vaga? "
                    "Com esses dados, posso indicar escolas da região. "
                    "Você pode responder, por exemplo, “Cuiabá, 4º ano”.")
    elif not resultado:
        resposta = (f"Em qual município você procura vaga para {serie}? "
                    "A Matrícula Web mostra as vagas por escola e turno.")
    elif not etapa:
        resposta = f"Para qual ano ou série você procura vaga em {resultado.municipio}?"
    else:
        municipio = resultado.municipio
        if resultado.nomes:
            exemplos = "\n".join(f"• {nome}" for nome in resultado.nomes)
            resposta = (f"Encontrei estas opções em {municipio} para essa etapa de ensino."
                        f"\n{exemplos}\n\nO Censo Escolar não informa vagas disponíveis. ")
            filtros = urlencode({"municipio": municipio, "etapa": etapa})
            fontes.append({"id": "ESCOLAS-SED07", "title": f"Ver escolas em {municipio}",
                           "url": f"#/escolas?{filtros}"})
        else:
            resposta = f"Não localizei escolas dessa etapa no cadastro de {municipio}.\n\n"
        resposta += (f"Na Matrícula Web, selecione {municipio} e {serie} "
                     "e confira as vagas por turno.")
    return ResultadoAgente(
        texto=resposta, fontes=fontes, revisao_necessaria=False, modelo=None,
        ferramentas=["localizar_escolas"] if consulta else [], versao_prompt=versao_prompt,
    )


def eh_consulta_protocolo_sem_numero(mensagem: str) -> bool:
    texto = _texto_normalizado(mensagem)
    return bool(
        not re.search(r"SEDUC-\d{4}-[\w-]+", mensagem, re.IGNORECASE)
        and _CONSULTA_SOLICITACAO_SEM_PROTOCOLO.search(texto)
        and not _COMO_ABRIR.search(texto)
    )


def orientar_protocolo(ferramentas: FerramentasPortal, versao_prompt: str) -> ResultadoAgente:
    itens = ferramentas.listar_solicitacoes(5) if ferramentas.listar_solicitacoes else []
    if not itens:
        return ResultadoAgente(
            texto=(
                "Sou o assistente virtual da SEDUC-MT. Não encontrei solicitações registradas na sua conta no momento. "
                "Se quiser consultar uma específica, informe o número do protocolo (ex.: SEDUC-2026-...) ou abra um novo atendimento."
            ),
            revisao_necessaria=False,
            modelo=None,
            ferramentas=["listar_solicitacoes"] if ferramentas.listar_solicitacoes else [],
            versao_prompt=versao_prompt,
        )
    if len(itens) == 1:
        item = itens[0]
        proto = item["protocolo"]
        situacao = item["situacao"]
        codigo = item.get("codigo_situacao", "")
        pendencias = item.get("pendencias") or []
        texto = f"Sou o assistente virtual da SEDUC-MT. Sua solicitação **{proto}** está na situação: **{situacao}**."
        if codigo == "respondida":
            texto += " A resposta oficial aprovada já está disponível nos detalhes do pedido."
        elif codigo == "aguardando_complementacao":
            if pendencias:
                texto += "\n\nPendência(s) para complementação:\n" + "\n".join(f"• {p}" for p in pendencias)
            texto += "\n\nAcesse o atendimento abaixo para enviar as informações ou anexos solicitados."
        else:
            texto += " Ainda não há decisão final aprovada; acompanhe as atualizações nos detalhes do atendimento."
        return ResultadoAgente(
            texto=texto,
            fontes=[{
                "id": f"PROTOCOLO-{proto}",
                "title": f"Abrir atendimento {proto}",
                "url": f"#/solicitacao/{item['request_id']}",
            }],
            revisao_necessaria=False,
            modelo=None,
            ferramentas=["listar_solicitacoes"],
            versao_prompt=versao_prompt,
        )

    linhas = []
    fontes = []
    for item in itens:
        proto = item["protocolo"]
        linha = f"• **{proto}** — {item['situacao']}"
        if item.get("codigo_situacao") == "aguardando_complementacao":
            linha += " (requer complementação)"
        linhas.append(linha)
        fontes.append({
            "id": f"PROTOCOLO-{proto}",
            "title": f"{proto} ({item['situacao']})",
            "url": f"#/solicitacao/{item['request_id']}",
        })
    return ResultadoAgente(
        texto=(
            "Sou o assistente virtual da SEDUC-MT. Encontrei estas solicitações recentes na sua conta — de qual delas você gostaria de saber?\n\n"
            + "\n".join(linhas)
            + "\n\nVocê pode informar o número do protocolo aqui (ex.: SEDUC-2026-...) ou clicar em uma das opções abaixo."
        ),
        fontes=fontes,
        revisao_necessaria=False,
        modelo=None,
        ferramentas=["listar_solicitacoes"],
        versao_prompt=versao_prompt,
    )


def orientar_chat(
    mensagem: str, historico: list[dict[str, str]], versao_prompt: str,
    ferramentas: FerramentasPortal, esclarecimento: str | None = None,
) -> ResultadoAgente | None:
    texto = _texto_normalizado(mensagem)
    if esclarecimento == "protocolo" or (
        eh_consulta_protocolo_sem_numero(mensagem)
        and ferramentas.listar_solicitacoes is not None
    ):
        return orientar_protocolo(ferramentas, versao_prompt)
    resposta = _PERGUNTAS.get(esclarecimento)
    if _SAUDACAO.fullmatch(texto):
        resposta = "Estou por aqui! Qual é a sua dúvida?"
    elif _PERGUNTA_GERAL_EJA.fullmatch(texto):
        resposta = ("A Educação de Jovens e Adultos (EJA) é uma forma de retomar os estudos "
                    "e concluir o ensino fundamental ou médio. " + _PERGUNTAS["eja"])
    elif _PERGUNTA_DOCUMENTOS.fullmatch(texto):
        assunto = _assunto_recente(historico)
        if servico_explicito(assunto) == "SED08" and not re.search(r"\b(matricula|certificacao)\b", assunto):
            resposta = "Você quer conferir os documentos para se matricular na EJA ou para a certificação?"
        elif not identificar_servicos_por_texto(assunto) and not re.search(r"\b(matricula|rematricula|transferencia|historico|certificado|certificacao|declaracao)\b", assunto):
            resposta = _PERGUNTAS["documentos"]
    elif not resposta:
        return _orientar_vagas(texto, historico, ferramentas, versao_prompt,
                               identificado=esclarecimento == "vagas")
    if resposta is None:
        return None
    return ResultadoAgente(texto=resposta, revisao_necessaria=False, modelo=None, versao_prompt=versao_prompt)
