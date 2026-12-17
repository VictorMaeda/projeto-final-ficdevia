"""Agente de triagem para abertura assistida de solicitações por chat em fases obrigatórias."""

from __future__ import annotations

import json
import re
from typing import Any, Literal, Protocol

from openai import OpenAI
from pydantic import BaseModel, ConfigDict, Field

from backend.domain import SERVICES, normalize, service_for
from engenharia_dados.extracao.pii import mascarar_pii, minimizar_para_modelo

VERSAO_PROMPT_ABERTURA = "seduc-abertura-chat-v1"

FINALIDADES_VALIDAS: tuple[str, ...] = (
    "Orientação",
    "Registro de pedido",
    "Conferência de documentos",
)
VINCULOS_VALIDOS: tuple[str, ...] = (
    "Mãe / pai",
    "Responsável legal",
    "Representante",
    "Outro",
)

FASES_PROTOCOLO_ABERTURA: tuple[tuple[str, str], ...] = (
    ("servico_e_objetivo", "Serviço e objetivo"),
    ("beneficiario", "Identificação do beneficiário"),
    ("dados_obrigatorios", "Dados obrigatórios do serviço"),
    ("esclarecimento_contexto", "Esclarecimento do contexto"),
    ("confirmacao_envio", "Revisão e envio"),
)

_KEYWORDS_SERVICO: dict[str, tuple[str, ...]] = {
    "SED02": ("transferencia", "transferir", "mudar de escola", "outra escola"),
    "SED03": ("renovacao", "renovar", "rematricula", "atualizacao cadastral"),
    "SED04": ("historico escolar", "historico", "vida escolar", "boletim antigo"),
    "SED05": ("certificado", "conclusao", "diploma", "encceja"),
    "SED06": ("declaracao", "atestado", "frequencia", "proficiencia"),
    "SED08": ("eja", "jovens e adultos", "supletivo"),
    "SED09": ("educacao especial", "aee", "paede", "deficiencia", "autismo", "hospitalar"),
    "SED10": ("conferir documentos", "documentacao para matricula", "checklist", "quais documentos"),
    "SED07": ("localizacao de escolas", "melhores escolas", "ideb", "quais escolas", "onde fica"),
    "SED01": ("matricula", "matricular", "vaga", "ingressar"),
}


class FaseProtocolo(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str
    titulo: str
    status: Literal["concluida", "atual", "pendente"]


class EstadoAberturaAtendimento(BaseModel):
    model_config = ConfigDict(extra="ignore")
    service_id: str | None = None
    service_title: str | None = None
    purpose: str | None = None
    beneficiary: Literal["self", "other"] | None = None
    student: str = ""
    relationship: str = ""
    fields: dict[str, str] = Field(default_factory=dict)
    description: str = ""
    contexto_suficiente: bool = False
    perguntas_realizadas: int = 0
    fase_atual: str = "servico_e_objetivo"
    fases: list[FaseProtocolo] = Field(default_factory=list)
    campos_faltantes: list[str] = Field(default_factory=list)
    sugestao_contexto: str = ""
    pronto_para_enviar: bool = False


class ExtracaoAberturaIA(BaseModel):
    model_config = ConfigDict(extra="forbid")
    service_id: str | None = None
    purpose: str | None = None
    beneficiary: Literal["self", "other"] | None = None
    student: str = ""
    relationship: str = ""
    fields: dict[str, str] = Field(default_factory=dict)
    description: str = ""
    contexto_suficiente: bool = False
    resposta_assistente: str = Field(default="", max_length=2500)


class RespostaAberturaChat(BaseModel):
    model_config = ConfigDict(extra="forbid")
    assistant_message: str
    draft_state: EstadoAberturaAtendimento
    mode: Literal["agno", "protocolo"]
    modelo: str | None = None
    versao_prompt: str = VERSAO_PROMPT_ABERTURA


class ProvedorAbertura(Protocol):
    def conduzir(self, entrada: dict[str, Any]) -> dict[str, Any]: ...


def _normalizar_opcao(valor: str | None, opcoes: list[str] | tuple[str, ...]) -> str | None:
    if not valor or not str(valor).strip():
        return None
    alvo = normalize(str(valor).strip())
    for opt in opcoes:
        if normalize(opt) == alvo:
            return opt
    # Preferir opcoes cujo texto completo aparece na frase do cidadao (da mais especifica para a menor)
    ordenadas = sorted(opcoes, key=lambda o: len(normalize(o)), reverse=True)
    for opt in ordenadas:
        opt_norm = normalize(opt)
        if re.search(rf"\b{re.escape(opt_norm)}\b", alvo):
            return opt
    correspondencias = [opt for opt in opcoes if len(alvo) >= 4 and alvo in normalize(opt)]
    if len(correspondencias) == 1:
        return correspondencias[0]
    return None


def _catalogo_resumido_para_ia() -> list[dict[str, Any]]:
    catalogo: list[dict[str, Any]] = []
    for srv in SERVICES:
        catalogo.append(
            {
                "id": srv["id"],
                "title": srv["title"],
                "description": srv["description"],
                "fields": [
                    {
                        "key": f["key"],
                        "label": f["label"],
                        "type": f["type"],
                        "required": f["required"],
                        **({"options": f["options"]} if f.get("options") else {}),
                    }
                    for f in srv["fields"]  # type: ignore[attr-defined]
                ],
            }
        )
    return catalogo


class ProvedorOpenAIAbertura:
    """Extrai campos do protocolo e conduz perguntas de esclarecimento via OpenAI JSON."""

    def __init__(self, *, chave: str, modelo: str, timeout: float):
        self.chave, self.modelo, self.timeout = chave, modelo, timeout

    def conduzir(self, entrada: dict[str, Any]) -> dict[str, Any]:
        kwargs_modelo: dict[str, Any] = {
            "model": self.modelo,
            "max_completion_tokens": 1100,
            "response_format": {"type": "json_object"},
            "messages": [
                {
                    "role": "system",
                    "content": (
                        "Você é o assistente de triagem para abertura de atendimentos da SEDUC-MT. "
                        "Seu papel é conduzir um protocolo em 5 fases obrigatórias antes do envio da solicitação:\n"
                        "1) servico_e_objetivo: definir service_id (SED01 a SED10) e purpose "
                        "('Orientação', 'Registro de pedido' ou 'Conferência de documentos').\n"
                        "2) beneficiario: confirmar se é para o próprio usuário ('self') ou outro estudante "
                        "('other' exigindo student e relationship dentre: Mãe / pai, Responsável legal, Representante, Outro).\n"
                        "3) dados_obrigatorios: preencher todos os campos obrigatórios (required=true) do serviço escolhido "
                        "usando exatamente as opções válidas quando houver options, e formato YYYY-MM-DD para datas.\n"
                        "4) esclarecimento_contexto: avaliar se há informações suficientes para consultar normas (RAG) e dados "
                        "estruturados (analytics_gold: escolas, Censo, IDEB, EJA, DREs, projetos). Se faltar contexto importante "
                        "(ex.: dúvida exata, etapa/turno/escola de interesse, período aproximado ou motivo do pedido), "
                        "marque contexto_suficiente=false e faça 1 ou 2 perguntas objetivas em resposta_assistente.\n"
                        "5) confirmacao_envio: quando fases 1-4 estiverem completas e consolidadas em description, "
                        "marque contexto_suficiente=true e apresente um resumo claro convidando o cidadão a revisar/anexar "
                        "documentos (se desejar) e clicar em Confirmar e enviar solicitação.\n"
                        "Regras: não invente dados nem prometa vagas; preserve campos já coletados em rascunho_atual; "
                        "responda apenas JSON com as chaves exatas: service_id, purpose, beneficiary, student, "
                        "relationship, fields, description, contexto_suficiente, resposta_assistente."
                    ),
                },
                {"role": "user", "content": json.dumps(entrada, ensure_ascii=False)},
            ],
        }
        if self.modelo.startswith(("gpt-5", "gpt-6", "o1", "o3", "o4")):
            kwargs_modelo["reasoning_effort"] = "none"
        with OpenAI(api_key=self.chave, timeout=self.timeout, max_retries=0) as cliente:
            resp = cliente.chat.completions.create(**kwargs_modelo)
        return json.loads(resp.choices[0].message.content or "{}")


def _inferir_servico_deterministico(texto_norm: str, atual: str | None) -> str | None:
    for codigo in ("SED01", "SED02", "SED03", "SED04", "SED05", "SED06", "SED07", "SED08", "SED09", "SED10"):
        if codigo.lower() in texto_norm:
            return codigo
    for codigo, kws in _KEYWORDS_SERVICO.items():
        if any(kw in texto_norm for kw in kws):
            return codigo
    return atual


def _inferir_finalidade_deterministica(texto_norm: str, atual: str | None) -> str | None:
    if any(t in texto_norm for t in ("conferir document", "conferencia de document", "checklist", "anexos suficientes")):
        return "Conferência de documentos"
    if any(t in texto_norm for t in ("registrar pedido", "registro de pedido", "abrir pedido", "protocolar pedido", "solicitar formalmente")):
        return "Registro de pedido"
    if any(t in texto_norm for t in ("orientacao", "orientar", "duvida", "saber", "consultar", "informacao", "listar", "melhores")):
        return "Orientação"
    return atual


def _extrair_deterministico(
    mensagem: str,
    rascunho: EstadoAberturaAtendimento,
    usuario_nome: str,
) -> ExtracaoAberturaIA:
    texto_norm = normalize(mensagem)
    service_id = _inferir_servico_deterministico(texto_norm, rascunho.service_id)
    purpose = _inferir_finalidade_deterministica(texto_norm, rascunho.purpose)

    beneficiary = rascunho.beneficiary
    student = rascunho.student
    relationship = rascunho.relationship

    if any(t in texto_norm for t in ("para mim", "meu nome", "proprio estudante", "eu mesmo", "eu mesma")):
        beneficiary = "self"
        student = usuario_nome
        relationship = "Próprio estudante"
    elif any(t in texto_norm for t in ("meu filho", "minha filha", "para meu filho", "para minha filha")):
        beneficiary = "other"
        relationship = relationship or "Mãe / pai"
    elif any(t in texto_norm for t in ("outro estudante", "para outra pessoa", "sob minha responsabilidade")):
        beneficiary = "other"
    elif "mae / pai" in texto_norm or "pai" in texto_norm or "mae" in texto_norm:
        if beneficiary == "other" or rascunho.fase_atual == "beneficiario":
            beneficiary = "other"
            relationship = "Mãe / pai"
    elif "responsavel legal" in texto_norm:
        beneficiary = "other"
        relationship = "Responsável legal"
    elif "representante" in texto_norm:
        beneficiary = "other"
        relationship = "Representante"

    if beneficiary == "other" and not student:
        match_nome = re.search(
            r"(?:estudante|aluno|aluna|filho|filha|nome)\s*[:\-]?\s*([A-ZÀ-Ýa-zà-ÿ]+(?:\s+[A-ZÀ-Ýa-zà-ÿ]+){1,4})",
            mensagem,
            re.IGNORECASE,
        )
        if match_nome:
            candidato = match_nome.group(1).strip(" .,;")
            candidato = re.split(r"\b(?:em|para|no|na|de|do|da|e)\b", candidato, maxsplit=1)[0].strip()
            if len(candidato) >= 3:
                student = candidato

    campos = dict(rascunho.fields)
    srv = service_for(service_id) if service_id else None
    if srv is not None:
        for campo in srv["fields"]:  # type: ignore[attr-defined]
            key = str(campo["key"])
            opcoes = campo.get("options") or []
            if opcoes:
                encontrada = _normalizar_opcao(mensagem, opcoes)
                if encontrada:
                    campos[key] = encontrada
            elif key == "ano_letivo":
                if "2027" in mensagem:
                    campos[key] = "2027"
                elif "2026" in mensagem:
                    campos[key] = "2026"
            elif key == "data_nascimento":
                match_data = re.search(r"\b(\d{4}-\d{2}-\d{2})\b", mensagem)
                if match_data:
                    campos[key] = match_data.group(1)
            elif key == "municipio" and not campos.get("municipio"):
                match_mun = re.search(
                    r"\b(?:[Ee]m|[Dd]e|[Mm]unic[íi]pio\s+(?:[Dd]e\s+)?|[Cc]idade\s+(?:[Dd]e\s+)?)\s*([A-ZÀ-Ý][a-zà-ÿ]+(?:\s+(?:de|da|do|dos|das)?\s*[A-ZÀ-Ý][a-zà-ÿ]+){0,3})",
                    mensagem,
                )
                if match_mun:
                    campos["municipio"] = match_mun.group(1).strip(" .,;")
                elif (
                    rascunho.fase_atual == "dados_obrigatorios"
                    and len(mensagem.strip()) <= 60
                    and srv is not None
                ):
                    primeiro_faltante = next(
                        (
                            str(f["key"])
                            for f in srv["fields"]  # type: ignore[attr-defined]
                            if f["required"] and not campos.get(str(f["key"]), "").strip()
                        ),
                        None,
                    )
                    if primeiro_faltante == "municipio":
                        campos["municipio"] = mensagem.strip(" .,")
            elif key in {"escola", "escola_origem", "periodo", "ano_conclusao"} and not campos.get(key):
                if rascunho.fase_atual == "dados_obrigatorios" and len(mensagem.strip()) <= 120:
                    # Quando está respondendo diretamente à pergunta do primeiro campo pendente
                    primeiro_faltante = next(
                        (
                            str(f["key"])
                            for f in srv["fields"]  # type: ignore[attr-defined]
                            if f["required"] and not campos.get(str(f["key"]), "").strip()
                        ),
                        None,
                    )
                    if primeiro_faltante == key:
                        campos[key] = mensagem.strip(" .,")

    desc_atual = rascunho.description.strip()
    msg_limpa = mensagem.strip()
    if msg_limpa:
        if not desc_atual:
            nova_desc = msg_limpa
        elif msg_limpa.lower() not in desc_atual.lower():
            nova_desc = f"{desc_atual}\n{msg_limpa}"
        else:
            nova_desc = desc_atual
    else:
        nova_desc = desc_atual

    contexto_ok = len(nova_desc) >= 20 and (
        rascunho.contexto_suficiente or rascunho.fase_atual == "esclarecimento_contexto"
    )

    return ExtracaoAberturaIA(
        service_id=service_id,
        purpose=purpose,
        beneficiary=beneficiary,
        student=student,
        relationship=relationship,
        fields=campos,
        description=nova_desc[:4500],
        contexto_suficiente=contexto_ok,
        resposta_assistente="",
    )


def _consolidar_estado_abertura(
    extracao: ExtracaoAberturaIA,
    rascunho_anterior: EstadoAberturaAtendimento,
    usuario_nome: str,
) -> EstadoAberturaAtendimento:
    service_id = extracao.service_id or rascunho_anterior.service_id
    srv = service_for(service_id) if service_id else None
    if srv is None:
        service_id = None

    purpose = _normalizar_opcao(extracao.purpose, FINALIDADES_VALIDAS) or _normalizar_opcao(
        rascunho_anterior.purpose, FINALIDADES_VALIDAS
    )

    beneficiary = extracao.beneficiary or rascunho_anterior.beneficiary
    if beneficiary == "self":
        student = usuario_nome
        relationship = "Próprio estudante"
    elif beneficiary == "other":
        student = (extracao.student or rascunho_anterior.student or "").strip()[:150]
        rel_raw = extracao.relationship or rascunho_anterior.relationship
        relationship = _normalizar_opcao(rel_raw, VINCULOS_VALIDOS) or ""
    else:
        student = ""
        relationship = ""

    campos_limpos: dict[str, str] = {}
    faltantes: list[str] = []
    if srv is not None:
        combinados = {**rascunho_anterior.fields, **extracao.fields}
        for f in srv["fields"]:  # type: ignore[attr-defined]
            chave = str(f["key"])
            bruto = str(combinados.get(chave, "") or "").strip()[:1000]
            if bruto and f.get("options"):
                bruto = _normalizar_opcao(bruto, f["options"]) or ""
            elif bruto and f["type"] == "date":
                try:
                    from datetime import datetime

                    datetime.strptime(bruto, "%Y-%m-%d")
                except ValueError:
                    bruto = ""
            if bruto:
                campos_limpos[chave] = bruto
            elif f["required"]:
                faltantes.append(str(f["label"]))

    descricao = (extracao.description or rascunho_anterior.description or "").strip()[:5000]

    fase1_ok = service_id is not None and purpose is not None
    fase2_ok = beneficiary == "self" or (
        beneficiary == "other" and bool(student) and bool(relationship)
    )
    fase3_ok = fase1_ok and not faltantes
    fase4_ok = (
        fase1_ok
        and fase2_ok
        and fase3_ok
        and len(descricao) >= 15
        and bool(extracao.contexto_suficiente)
    )

    if not fase1_ok:
        fase_atual = "servico_e_objetivo"
    elif not fase2_ok:
        fase_atual = "beneficiario"
    elif not fase3_ok:
        fase_atual = "dados_obrigatorios"
    elif not fase4_ok:
        fase_atual = "esclarecimento_contexto"
    else:
        fase_atual = "confirmacao_envio"

    ordem = [f[0] for f in FASES_PROTOCOLO_ABERTURA]
    idx_atual = ordem.index(fase_atual)
    fases = []
    for idx, (fid, titulo) in enumerate(FASES_PROTOCOLO_ABERTURA):
        if fid == "confirmacao_envio" and fase_atual == "confirmacao_envio":
            st: Literal["concluida", "atual", "pendente"] = "atual"
        elif idx < idx_atual:
            st = "concluida"
        elif idx == idx_atual:
            st = "atual"
        else:
            st = "pendente"
        fases.append(FaseProtocolo(id=fid, titulo=titulo, status=st))

    sugestao_contexto = ""
    if fase_atual == "esclarecimento_contexto" and srv is not None:
        sugestao_contexto = f"Detalhar contexto de {srv['title']} para subsidiar consulta no acervo e banco analítico."

    return EstadoAberturaAtendimento(
        service_id=service_id,
        service_title=str(srv["title"]) if srv is not None else None,
        purpose=purpose,
        beneficiary=beneficiary,
        student=student,
        relationship=relationship,
        fields=campos_limpos,
        description=descricao,
        contexto_suficiente=fase4_ok,
        perguntas_realizadas=rascunho_anterior.perguntas_realizadas + 1,
        fase_atual=fase_atual,
        fases=fases,
        campos_faltantes=faltantes,
        sugestao_contexto=sugestao_contexto,
        pronto_para_enviar=fase_atual == "confirmacao_envio",
    )


def _montar_pergunta_protocolo(estado: EstadoAberturaAtendimento, usuario_nome: str) -> str:
    if estado.fase_atual == "servico_e_objetivo":
        if not estado.service_id:
            return (
                "Para iniciarmos a abertura do seu atendimento, qual serviço você precisa "
                "(por exemplo: matrícula, transferência, histórico, certificado, declaração, "
                "localização de escolas ou EJA) e qual é o objetivo do pedido "
                "(Orientação, Registro de pedido ou Conferência de documentos)?"
            )
        return (
            f"Identifiquei o serviço **{estado.service_title}**. Qual é o objetivo do pedido: "
            "**Orientação**, **Registro de pedido** ou **Conferência de documentos**?"
        )

    if estado.fase_atual == "beneficiario":
        if estado.beneficiary == "other":
            faltam = []
            if not estado.student:
                faltam.append("o **nome completo do estudante**")
            if not estado.relationship:
                faltam.append("seu **vínculo** (Mãe / pai, Responsável legal, Representante ou Outro)")
            return "Como o pedido é para outro estudante, informe " + " e ".join(faltam) + "."
        return (
            f"Este atendimento é **para você mesmo ({usuario_nome})** ou **para outro estudante**? "
            "(Se for para outra pessoa, informe também o nome do estudante e seu vínculo.)"
        )

    if estado.fase_atual == "dados_obrigatorios":
        faltantes = ", ".join(estado.campos_faltantes[:3])
        return (
            f"Para prosseguir com **{estado.service_title}**, ainda preciso dos seguintes dados "
            f"obrigatórios: **{faltantes}**."
        )

    if estado.fase_atual == "esclarecimento_contexto":
        return (
            f"Já tenho os dados básicos de **{estado.service_title}**. Para aprofundar a análise e "
            "as consultas do portal antes do envio, há mais algum detalhe específico do seu caso "
            "(como escola de preferência, turno/horário, série exata ou dúvida pontual)? Se já estiver "
            "completo, confirme os detalhes finais para gerarmos o resumo."
        )

    resumo_campos = ", ".join(f"{k}: {v}" for k, v in estado.fields.items() if v)
    return (
        "Protocolo de abertura concluído. Confira o resumo estruturado ao lado:\n"
        f"- **Serviço:** {estado.service_title} ({estado.purpose})\n"
        f"- **Beneficiário:** {estado.student} ({estado.relationship})\n"
        f"- **Dados coletados:** {resumo_campos or 'Sem campos adicionais'}\n\n"
        "Se desejar, anexe arquivos abaixo e clique em **Confirmar e enviar solicitação**."
    )


class AgenteAberturaAtendimento:
    """Conduz triagem conversacional com fases obrigatórias antes da criação do protocolo."""

    def __init__(
        self,
        *,
        provedor: ProvedorAbertura | None = None,
        modelo: str = "gpt-4o-mini",
        chave: str = "",
        timeout: float = 25.0,
    ):
        self.modelo = modelo
        self.chave = chave
        self.timeout = timeout
        if provedor is not None:
            self.provedor: ProvedorAbertura | None = provedor
        elif chave:
            self.provedor = ProvedorOpenAIAbertura(chave=chave, modelo=modelo, timeout=timeout)
        else:
            self.provedor = None

    def avancar(
        self,
        mensagem: str,
        *,
        historico: list[dict[str, str]] | None = None,
        rascunho: dict[str, Any] | EstadoAberturaAtendimento | None = None,
        usuario_nome: str = "Cidadão",
    ) -> RespostaAberturaChat:
        estado_anterior = (
            rascunho
            if isinstance(rascunho, EstadoAberturaAtendimento)
            else EstadoAberturaAtendimento.model_validate(rascunho or {})
        )
        msg_segura = mascarar_pii(mensagem.strip()).texto_mascarado
        hist_seguro = [
            {
                "papel": str(item.get("role") or item.get("papel") or "user"),
                "conteudo": mascarar_pii(str(item.get("text") or item.get("conteudo") or "")[:1500]).texto_mascarado,
            }
            for item in (historico or [])[-10:]
        ]

        usou_ia = False
        extracao: ExtracaoAberturaIA | None = None
        if self.provedor is not None:
            entrada = minimizar_para_modelo(
                {
                    "usuario_nome": usuario_nome.split()[0],
                    "mensagem_atual": msg_segura,
                    "historico": hist_seguro,
                    "rascunho_atual": estado_anterior.model_dump(mode="json"),
                    "catalogo_servicos": _catalogo_resumido_para_ia(),
                }
            )
            try:
                bruto = self.provedor.conduzir(entrada)
                extracao = ExtracaoAberturaIA.model_validate(bruto)
                usou_ia = True
            except Exception:
                extracao = None

        if extracao is None:
            extracao = _extrair_deterministico(msg_segura, estado_anterior, usuario_nome)

        novo_estado = _consolidar_estado_abertura(extracao, estado_anterior, usuario_nome)
        # Se a IA deu uma resposta coerente e a fase não regrediu para faltar algo que ela ignorou, usa ou complementa
        if usou_ia and extracao.resposta_assistente.strip():
            texto_assistente = extracao.resposta_assistente.strip()
            if novo_estado.fase_atual == "dados_obrigatorios" and novo_estado.campos_faltantes:
                # Garante menção explícita aos campos obrigatórios pendentes caso o modelo esqueça algum
                if not any(
                    normalize(campo) in normalize(texto_assistente)
                    for campo in novo_estado.campos_faltantes
                ):
                    texto_assistente += "\n\nDados obrigatórios pendentes: " + ", ".join(
                        novo_estado.campos_faltantes
                    ) + "."
        else:
            texto_assistente = _montar_pergunta_protocolo(novo_estado, usuario_nome)

        return RespostaAberturaChat(
            assistant_message=texto_assistente,
            draft_state=novo_estado,
            mode="agno" if usou_ia else "protocolo",
            modelo=self.modelo if usou_ia else None,
            versao_prompt=VERSAO_PROMPT_ABERTURA,
        )
