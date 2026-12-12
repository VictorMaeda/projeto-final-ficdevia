-- SEDUC: complemento do schema public exportado em 11/12/2026.
-- Executar inteiro, uma vez, no banco seduc_dados (PostgreSQL 16+).
-- Parte 1: sem extensões; reutiliza os schemas de apoio existentes.
-- Para instalação nova sobre os DDLs exportados. Não reaplicar sobre a proposta antiga.
BEGIN;
SET LOCAL lock_timeout = '10s';
SET LOCAL search_path = public, pg_catalog;
SELECT pg_advisory_xact_lock(73121001);

CREATE TABLE public.schema_migrations (
    versao text PRIMARY KEY,
    aplicada_em timestamptz NOT NULL DEFAULT now(),
    aplicada_por text NOT NULL DEFAULT session_user
);
INSERT INTO public.schema_migrations(versao) VALUES ('001_base_sem_pgvector');

-- Identidade autenticada pelo backend/IdP; nunca armazenar senha em texto.
CREATE TABLE public.usuarios (
    id varchar(100) PRIMARY KEY,
    nome varchar(200) NOT NULL,
    perfil text NOT NULL CHECK (perfil IN ('cidadao','revisor','gestor','administrador')),
    solicitante_id integer UNIQUE REFERENCES public.solicitantes(id),
    ativo boolean NOT NULL DEFAULT true,
    criado_em timestamptz NOT NULL DEFAULT now(),
    CHECK (perfil <> 'cidadao' OR solicitante_id IS NOT NULL)
);

-- Reutiliza o catálogo existente; não cria outro cadastro de serviços.
ALTER TABLE public.solicitacoes ADD COLUMN servico_codigo varchar(16)
 REFERENCES analytics_gold.dim_servico_seduc(codigo);
UPDATE public.solicitacoes SET servico_codigo=categoria
 WHERE categoria IN (SELECT codigo FROM analytics_gold.dim_servico_seduc);

CREATE TABLE public.extracoes_documentos (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    anexo_id integer NOT NULL REFERENCES public.anexos(id),
    versao integer NOT NULL CHECK (versao>0),
    metodo text NOT NULL CHECK (metodo IN ('texto','ocr','transcricao','json','docx','xlsx','csv')),
    pagina integer CHECK (pagina>0),
    linha integer CHECK (linha>0),
    aba text,
    referencia_origem text NOT NULL,
    texto_extraido text,
    dados_estruturados jsonb NOT NULL DEFAULT '{}',
    inconsistencias jsonb NOT NULL DEFAULT '[]' CHECK (jsonb_typeof(inconsistencias)='array'),
    versao_esquema text NOT NULL,
    ferramenta text NOT NULL,
    modelo text,
    criado_em timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX ix_extracoes_anexo_versao ON public.extracoes_documentos(anexo_id,versao);

-- Chunks derivados dos elementos existentes; catálogo e versões permanecem
-- em catalogo_local e acervo_estruturado. Sem embeddings nesta etapa.
CREATE TABLE public.acervo_trechos (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    elemento_id integer NOT NULL REFERENCES acervo_estruturado.documentos_elementos(id),
    ordem integer NOT NULL CHECK (ordem>=0),
    conteudo text NOT NULL CHECK (length(btrim(conteudo))>0),
    pagina integer CHECK (pagina>0),
    referencia_origem text NOT NULL,
    sha256 varchar(64) NOT NULL CHECK (sha256 ~ '^[0-9a-f]{64}$'),
    versao_segmentacao text NOT NULL,
    criado_em timestamptz NOT NULL DEFAULT now(),
    UNIQUE(elemento_id,ordem,versao_segmentacao)
);
CREATE INDEX ix_acervo_trechos_elemento ON public.acervo_trechos(elemento_id);
CREATE INDEX ix_acervo_trechos_busca ON public.acervo_trechos USING gin(to_tsvector('portuguese',conteudo));
CREATE VIEW public.vw_acervo_recuperavel AS
 SELECT t.*, f.codigo_documento AS identificador,f.titulo,f.url_origem,
        v.numero_versao AS versao_documento,v.id AS versao_documento_id,f.id AS fonte_id
 FROM public.acervo_trechos t
 JOIN acervo_estruturado.documentos_elementos e ON e.id=t.elemento_id
 JOIN acervo_estruturado.documentos_versoes v ON v.id=e.versao_documento_id
 JOIN catalogo_local.fontes_acervo f ON f.id=v.fonte_id
 WHERE f.autorizado AND v.vigente
 AND (f.vigencia_inicio IS NULL OR f.vigencia_inicio<=CURRENT_DATE)
 AND (f.vigencia_fim IS NULL OR f.vigencia_fim>=CURRENT_DATE);
-- status_vigencia é texto livre no DDL de origem. O backend deve manter
-- autorizado, vigente e datas coerentes quando a fonte for revogada.

CREATE TABLE public.dicionario_fontes (
    dicionario_id integer REFERENCES public.dicionarios_resposta(id),
    trecho_id bigint REFERENCES public.acervo_trechos(id),
    pontuacao double precision,
    citacao text NOT NULL,
    PRIMARY KEY(dicionario_id,trecho_id)
);

CREATE TABLE public.pendencias (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    solicitacao_id integer NOT NULL REFERENCES public.solicitacoes(id),
    descricao text NOT NULL,
    campo text,
    criada_em timestamptz NOT NULL DEFAULT now(),
    resolvida_em timestamptz,
    resolvida_por varchar(100) REFERENCES public.usuarios(id),
    resolucao text,
    CHECK (resolvida_em IS NULL OR (resolvida_por IS NOT NULL AND resolucao IS NOT NULL AND resolvida_em>=criada_em))
);
CREATE INDEX ix_pendencias_abertas ON public.pendencias(solicitacao_id) WHERE resolvida_em IS NULL;
CREATE TABLE public.complementacoes (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    solicitacao_id integer NOT NULL REFERENCES public.solicitacoes(id),
    autor_id varchar(100) NOT NULL REFERENCES public.usuarios(id),
    texto text NOT NULL,
    criado_em timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE public.conversas (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    solicitante_id integer NOT NULL REFERENCES public.solicitantes(id),
    criado_em timestamptz NOT NULL DEFAULT now(),
    encerrado_em timestamptz
);
CREATE TABLE public.mensagens_chat (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    conversa_id bigint NOT NULL REFERENCES public.conversas(id),
    papel text NOT NULL CHECK (papel IN ('usuario','assistente','humano')),
    conteudo text NOT NULL,
    fontes jsonb NOT NULL DEFAULT '[]' CHECK (jsonb_typeof(fontes)='array'),
    modelo text,
    versao_prompt text,
    criado_em timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX ix_mensagens_conversa ON public.mensagens_chat(conversa_id,id);

CREATE TABLE public.execucoes_agente (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    solicitacao_id integer REFERENCES public.solicitacoes(id),
    chave_idempotencia text NOT NULL UNIQUE,
    tarefa text NOT NULL,
    estado text NOT NULL DEFAULT 'pendente' CHECK (estado IN ('pendente','executando','concluida','erro','revisao_humana')),
    tentativa integer NOT NULL DEFAULT 0 CHECK (tentativa>=0),
    max_tentativas integer NOT NULL DEFAULT 3 CHECK (max_tentativas>0),
    chamadas integer NOT NULL DEFAULT 0 CHECK (chamadas>=0),
    max_chamadas integer NOT NULL DEFAULT 20 CHECK (max_chamadas>0),
    limite_segundos integer NOT NULL DEFAULT 120 CHECK (limite_segundos>0),
    checkpoint jsonb NOT NULL DEFAULT '{}',
    erro text,
    iniciado_em timestamptz,
    atualizado_em timestamptz NOT NULL DEFAULT now(),
    finalizado_em timestamptz,
    CHECK (tentativa<=max_tentativas AND chamadas<=max_chamadas)
);
ALTER TABLE public.auditoria_eventos ADD COLUMN execucao_id bigint REFERENCES public.execucoes_agente(id);
CREATE INDEX ix_execucoes_estado ON public.execucoes_agente(estado,atualizado_em);

-- Relatório agregado e decisão gerencial são distintos da resposta individual.
CREATE TABLE public.relatorios_gerenciais (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    identificador text NOT NULL,
    versao integer NOT NULL CHECK (versao>0),
    periodo_inicio timestamptz NOT NULL,
    periodo_fim timestamptz NOT NULL,
    filtros jsonb NOT NULL DEFAULT '{}',
    versao_dados text NOT NULL,
    indicadores jsonb NOT NULL CHECK (jsonb_typeof(indicadores)='object'),
    fontes jsonb NOT NULL DEFAULT '[]',
    minuta text NOT NULL,
    modelo text,
    versao_prompt text,
    criado_por varchar(100) NOT NULL REFERENCES public.usuarios(id),
    criado_em timestamptz NOT NULL DEFAULT now(),
    UNIQUE(identificador,versao),
    CHECK (periodo_fim>periodo_inicio)
);
CREATE TABLE public.revisoes_relatorios (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    relatorio_id bigint NOT NULL UNIQUE REFERENCES public.relatorios_gerenciais(id),
    decisao text NOT NULL CHECK (decisao IN ('aprovada','reprovada','correcao')),
    revisor_id varchar(100) NOT NULL REFERENCES public.usuarios(id),
    justificativa text NOT NULL CHECK (length(btrim(justificativa))>0),
    texto_revisado text NOT NULL,
    criado_em timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE public.entregas_respostas (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    revisao_id integer NOT NULL UNIQUE REFERENCES public.revisoes_humanas(id),
    canal text NOT NULL,
    resposta_publica text NOT NULL CHECK (length(btrim(resposta_publica))>0),
    entregue_em timestamptz NOT NULL DEFAULT now(),
    chave_idempotencia text NOT NULL UNIQUE
);

-- Reforços que não descartam dados legados. Falham atomicamente se houver
-- inconsistências; corrigir o registro indicado antes de tentar novamente.
ALTER TABLE public.dicionarios_resposta ADD CONSTRAINT ck_dicionario_versao_positiva CHECK (versao>0);
ALTER TABLE public.dicionarios_resposta ADD CONSTRAINT ck_dicionario_objeto CHECK (json_typeof(dados_json)='object');
ALTER TABLE public.anexos ADD CONSTRAINT ck_anexo_tamanho CHECK (tamanho_bytes>=0);
CREATE INDEX ix_solicitacoes_periodo_categoria_situacao ON public.solicitacoes(criado_em,categoria,situacao);
CREATE INDEX ix_historico_solicitacao_data ON public.historico_estados(solicitacao_id,criado_em);

CREATE FUNCTION public.impedir_alteracao_historica() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
 RAISE EXCEPTION 'Registro histórico de % é imutável; crie uma nova versão/evento',TG_TABLE_NAME;
END $$;
CREATE TRIGGER tg_revisoes_imutaveis BEFORE UPDATE OR DELETE ON public.revisoes_humanas
 FOR EACH ROW EXECUTE FUNCTION public.impedir_alteracao_historica();
CREATE TRIGGER tg_revisoes_relatorio_imutaveis BEFORE UPDATE OR DELETE ON public.revisoes_relatorios
 FOR EACH ROW EXECUTE FUNCTION public.impedir_alteracao_historica();
CREATE TRIGGER tg_entregas_imutaveis BEFORE UPDATE OR DELETE ON public.entregas_respostas
 FOR EACH ROW EXECUTE FUNCTION public.impedir_alteracao_historica();
CREATE TRIGGER tg_auditoria_imutavel BEFORE UPDATE OR DELETE ON public.auditoria_eventos
 FOR EACH ROW EXECUTE FUNCTION public.impedir_alteracao_historica();

CREATE FUNCTION public.proteger_dicionario() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE sid integer; vid integer;
BEGIN
 IF TG_OP='DELETE' THEN
   RAISE EXCEPTION 'Dicionários são versionados; exclusão não permitida';
 END IF;
 sid:=NEW.solicitacao_id; vid:=NEW.versao;
 -- Serializa geração, revisão e entrega pela mesma solicitação.
 PERFORM 1 FROM public.solicitacoes WHERE id=sid FOR UPDATE;
 IF TG_OP='UPDATE' THEN
   IF NEW.solicitacao_id<>OLD.solicitacao_id OR NEW.versao<>OLD.versao THEN
     RAISE EXCEPTION 'Identidade e versão do dicionário são imutáveis';
   END IF;
   IF EXISTS (SELECT 1 FROM public.revisoes_humanas WHERE dicionario_id=OLD.id)
      AND (to_jsonb(NEW)-'publicavel'-'atualizado_em') IS DISTINCT FROM
          (to_jsonb(OLD)-'publicavel'-'atualizado_em') THEN
     RAISE EXCEPTION 'Versão já revisada; crie uma nova versão';
   END IF;
 END IF;
 IF NEW.publicavel AND NOT EXISTS (
   SELECT 1 FROM public.revisoes_humanas r WHERE r.dicionario_id=NEW.id
   AND r.solicitacao_id=sid AND r.versao_revisada=vid AND r.decisao='aprovada'
 ) THEN RAISE EXCEPTION 'Publicação exige aprovação humana desta versão'; END IF;
 RETURN NEW;
END $$;
CREATE TRIGGER tg_proteger_dicionario BEFORE INSERT OR UPDATE OR DELETE ON public.dicionarios_resposta
 FOR EACH ROW EXECUTE FUNCTION public.proteger_dicionario();

CREATE FUNCTION public.validar_revisao_individual() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE d public.dicionarios_resposta; s public.solicitacoes;
BEGIN
 SELECT * INTO STRICT s FROM public.solicitacoes WHERE id=NEW.solicitacao_id FOR UPDATE;
 SELECT * INTO STRICT d FROM public.dicionarios_resposta WHERE id=NEW.dicionario_id FOR UPDATE;
 IF s.situacao<>'aguardando_revisao' THEN
   RAISE EXCEPTION 'Solicitação deve estar aguardando_revisao';
 END IF;
 IF d.solicitacao_id<>s.id OR d.versao<>NEW.versao_revisada OR d.versao<>s.versao_atual
 OR EXISTS(SELECT 1 FROM public.dicionarios_resposta WHERE solicitacao_id=s.id AND versao>d.versao) THEN
   RAISE EXCEPTION 'Revisão deve corresponder à solicitação e à versão atual';
 END IF;
 IF NEW.decisao NOT IN ('aprovada','reprovada','correcao') THEN
   RAISE EXCEPTION 'Decisão inválida: use aprovada, reprovada ou correcao';
 END IF;
 IF NOT EXISTS(SELECT 1 FROM public.usuarios WHERE id=NEW.revisor_id AND ativo
               AND perfil IN ('revisor','gestor','administrador')) THEN
   RAISE EXCEPTION 'Revisor não cadastrado, inativo ou sem perfil autorizado';
 END IF;
 IF NEW.justificativa IS NULL OR btrim(NEW.justificativa)='' THEN
   RAISE EXCEPTION 'Justificativa é obrigatória';
 END IF;
 IF EXISTS(SELECT 1 FROM public.revisoes_humanas WHERE dicionario_id=d.id) THEN
   RAISE EXCEPTION 'Versão já revisada; uma correção exige nova versão';
 END IF;
 IF NEW.decisao='aprovada' AND EXISTS(SELECT 1 FROM public.pendencias WHERE solicitacao_id=s.id AND resolvida_em IS NULL) THEN
   RAISE EXCEPTION 'Resolva as pendências antes de aprovar';
 END IF;
 IF NEW.decisao='aprovada' AND (json_typeof(d.dados_json->'resposta_publica') IS DISTINCT FROM 'string'
     OR coalesce(btrim(d.dados_json->>'resposta_publica'),'')='') THEN
   RAISE EXCEPTION 'Preencha resposta_publica no dicionário antes da aprovação';
 END IF;
 IF NEW.decisao='aprovada' AND EXISTS(
   SELECT 1 FROM public.dicionario_fontes f WHERE f.dicionario_id=d.id
   AND NOT EXISTS(SELECT 1 FROM public.vw_acervo_recuperavel a WHERE a.id=f.trecho_id)
 ) THEN RAISE EXCEPTION 'Há fontes excluídas, não autorizadas ou fora de vigência'; END IF;
 RETURN NEW;
END $$;
CREATE TRIGGER tg_validar_revisao BEFORE INSERT ON public.revisoes_humanas
 FOR EACH ROW EXECUTE FUNCTION public.validar_revisao_individual();
CREATE FUNCTION public.marcar_dicionario_aprovado() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
 UPDATE public.dicionarios_resposta SET publicavel=(NEW.decisao='aprovada'),atualizado_em=now()
 WHERE id=NEW.dicionario_id;
 RETURN NEW;
END $$;
CREATE TRIGGER tg_marcar_aprovacao AFTER INSERT ON public.revisoes_humanas
 FOR EACH ROW EXECUTE FUNCTION public.marcar_dicionario_aprovado();

CREATE FUNCTION public.validar_entrega() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE r public.revisoes_humanas; d public.dicionarios_resposta; s public.solicitacoes;
BEGIN
 SELECT * INTO STRICT r FROM public.revisoes_humanas WHERE id=NEW.revisao_id;
 SELECT * INTO STRICT s FROM public.solicitacoes WHERE id=r.solicitacao_id FOR UPDATE;
 SELECT * INTO STRICT d FROM public.dicionarios_resposta WHERE id=r.dicionario_id;
 IF s.situacao<>'aprovada' OR r.decisao<>'aprovada' OR NOT d.publicavel OR d.solicitacao_id<>s.id
 OR r.versao_revisada<>d.versao OR s.versao_atual<>d.versao
 OR EXISTS(SELECT 1 FROM public.dicionarios_resposta WHERE solicitacao_id=s.id AND versao>d.versao) THEN
   RAISE EXCEPTION 'Entrega exige aprovação individual da versão atual';
 END IF;
 -- Campo específico, autorizado para divulgação, dentro do dicionário revisado.
 IF NEW.resposta_publica IS DISTINCT FROM d.dados_json->>'resposta_publica' THEN
   RAISE EXCEPTION 'Texto entregue difere do campo resposta_publica aprovado';
 END IF;
 IF EXISTS(SELECT 1 FROM public.pendencias WHERE solicitacao_id=s.id AND resolvida_em IS NULL) THEN
   RAISE EXCEPTION 'Entrega bloqueada por pendências abertas';
 END IF;
 IF EXISTS(SELECT 1 FROM public.dicionario_fontes f WHERE f.dicionario_id=d.id
   AND NOT EXISTS(SELECT 1 FROM public.vw_acervo_recuperavel a WHERE a.id=f.trecho_id)) THEN
   RAISE EXCEPTION 'Entrega bloqueada por fonte indisponível';
 END IF;
 RETURN NEW;
END $$;
CREATE TRIGGER tg_validar_entrega BEFORE INSERT ON public.entregas_respostas
 FOR EACH ROW EXECUTE FUNCTION public.validar_entrega();

CREATE FUNCTION public.proteger_fontes_revisadas() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE did integer;
BEGIN
 IF TG_OP='DELETE' THEN did:=OLD.dicionario_id; ELSE did:=NEW.dicionario_id; END IF;
 PERFORM 1 FROM public.dicionarios_resposta WHERE id=did FOR UPDATE;
 IF EXISTS(SELECT 1 FROM public.revisoes_humanas WHERE dicionario_id=did)
 OR (TG_OP='UPDATE' AND EXISTS(SELECT 1 FROM public.revisoes_humanas WHERE dicionario_id=OLD.dicionario_id)) THEN
   RAISE EXCEPTION 'Fontes de uma versão revisada são imutáveis';
 END IF;
 IF TG_OP='DELETE' THEN RETURN OLD; END IF;
 RETURN NEW;
END $$;
CREATE TRIGGER tg_proteger_fontes BEFORE INSERT OR UPDATE OR DELETE ON public.dicionario_fontes
 FOR EACH ROW EXECUTE FUNCTION public.proteger_fontes_revisadas();

CREATE FUNCTION public.controlar_estado_solicitacao() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE permitido boolean;
BEGIN
 IF TG_OP='INSERT' THEN
   IF NEW.situacao<>'recebida' OR NEW.versao_atual<>1 THEN
     RAISE EXCEPTION 'Solicitação deve iniciar em recebida, versão 1';
   END IF;
 ELSE
   IF NEW.protocolo<>OLD.protocolo OR NEW.solicitante_id<>OLD.solicitante_id THEN
     RAISE EXCEPTION 'Protocolo e titular são imutáveis';
   END IF;
   IF NEW.versao_atual<>OLD.versao_atual AND
      (NEW.versao_atual<>OLD.versao_atual+1 OR NEW.situacao<>'em_processamento') THEN
     RAISE EXCEPTION 'Nova versão deve incrementar uma unidade e retornar ao processamento';
   END IF;
   IF NEW.situacao<>OLD.situacao THEN
     permitido:=CASE OLD.situacao
       WHEN 'recebida' THEN NEW.situacao IN ('em_processamento','aguardando_complementacao')
       WHEN 'em_processamento' THEN NEW.situacao IN ('aguardando_revisao','aguardando_complementacao','erro_processamento')
       WHEN 'aguardando_complementacao' THEN NEW.situacao='em_processamento'
       WHEN 'erro_processamento' THEN NEW.situacao='em_processamento'
       WHEN 'aguardando_revisao' THEN NEW.situacao IN ('aprovada','reprovada','em_correcao','aguardando_complementacao')
       WHEN 'reprovada' THEN NEW.situacao IN ('em_correcao','em_processamento')
       WHEN 'em_correcao' THEN NEW.situacao='em_processamento'
       WHEN 'aprovada' THEN NEW.situacao IN ('respondida','em_processamento')
       WHEN 'respondida' THEN NEW.situacao='em_processamento'
       ELSE false END;
     IF NOT permitido THEN RAISE EXCEPTION 'Transição inválida: % -> %',OLD.situacao,NEW.situacao; END IF;
   END IF;
 END IF;
 IF NEW.situacao IN ('aprovada','respondida') AND NOT EXISTS(
   SELECT 1 FROM public.dicionarios_resposta d JOIN public.revisoes_humanas r ON r.dicionario_id=d.id
   WHERE d.solicitacao_id=NEW.id AND d.versao=NEW.versao_atual AND d.publicavel AND r.decisao='aprovada'
   AND r.solicitacao_id=NEW.id AND r.versao_revisada=NEW.versao_atual
 ) THEN RAISE EXCEPTION 'Estado exige aprovação individual da versão atual'; END IF;
 IF NEW.situacao='respondida' AND NOT EXISTS(
   SELECT 1 FROM public.entregas_respostas e JOIN public.revisoes_humanas r ON r.id=e.revisao_id
   WHERE r.solicitacao_id=NEW.id AND r.versao_revisada=NEW.versao_atual
 ) THEN RAISE EXCEPTION 'Estado respondida exige entrega registrada'; END IF;
 NEW.atualizado_em:=now();
 RETURN NEW;
END $$;
CREATE TRIGGER tg_controlar_estado BEFORE INSERT OR UPDATE ON public.solicitacoes
 FOR EACH ROW EXECUTE FUNCTION public.controlar_estado_solicitacao();
CREATE FUNCTION public.registrar_estado_solicitacao() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
 IF TG_OP='INSERT' THEN
   INSERT INTO public.historico_estados(solicitacao_id,situacao_nova,motivo,autor_id,criado_em)
   VALUES(NEW.id,NEW.situacao,'Registro inicial',nullif(current_setting('app.usuario_id',true),''),now());
 ELSIF NEW.situacao<>OLD.situacao THEN
   INSERT INTO public.historico_estados(solicitacao_id,situacao_anterior,situacao_nova,motivo,autor_id,criado_em)
   VALUES(NEW.id,OLD.situacao,NEW.situacao,nullif(current_setting('app.motivo',true),''),
          nullif(current_setting('app.usuario_id',true),''),now());
 END IF;
 RETURN NEW;
END $$;
CREATE TRIGGER tg_registrar_estado AFTER INSERT OR UPDATE ON public.solicitacoes
 FOR EACH ROW EXECUTE FUNCTION public.registrar_estado_solicitacao();

CREATE VIEW public.vw_respostas_publicadas AS
 SELECT s.protocolo,s.solicitante_id,d.versao,e.canal,e.resposta_publica,e.entregue_em
 FROM public.entregas_respostas e JOIN public.revisoes_humanas r ON r.id=e.revisao_id
 JOIN public.dicionarios_resposta d ON d.id=r.dicionario_id
 JOIN public.solicitacoes s ON s.id=d.solicitacao_id
 WHERE r.decisao='aprovada' AND d.publicavel AND d.versao=s.versao_atual AND s.situacao='respondida';

CREATE FUNCTION public.proteger_relatorio() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
 IF EXISTS(SELECT 1 FROM public.revisoes_relatorios WHERE relatorio_id=OLD.id) THEN
   RAISE EXCEPTION 'Relatório revisado é imutável; crie outra versão';
 END IF;
 IF TG_OP='DELETE' THEN RETURN OLD; END IF;
 RETURN NEW;
END $$;
CREATE TRIGGER tg_proteger_relatorio BEFORE UPDATE OR DELETE ON public.relatorios_gerenciais
 FOR EACH ROW EXECUTE FUNCTION public.proteger_relatorio();
CREATE FUNCTION public.validar_revisao_relatorio() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
 PERFORM 1 FROM public.relatorios_gerenciais WHERE id=NEW.relatorio_id FOR UPDATE;
 IF NOT EXISTS(SELECT 1 FROM public.usuarios WHERE id=NEW.revisor_id AND ativo
               AND perfil IN ('gestor','administrador')) THEN
   RAISE EXCEPTION 'Revisão gerencial exige gestor ou administrador ativo';
 END IF;
 RETURN NEW;
END $$;
CREATE TRIGGER tg_validar_revisao_relatorio BEFORE INSERT ON public.revisoes_relatorios
 FOR EACH ROW EXECUTE FUNCTION public.validar_revisao_relatorio();
CREATE VIEW public.vw_relatorios_aprovados AS
 SELECT g.id,g.identificador,g.versao,g.periodo_inicio,g.periodo_fim,g.filtros,g.indicadores,
        r.texto_revisado,r.revisor_id,r.criado_em AS aprovado_em
 FROM public.relatorios_gerenciais g JOIN public.revisoes_relatorios r ON r.relatorio_id=g.id
 WHERE r.decisao='aprovada';

-- Uma linha por protocolo: sem multiplicação por anexos, revisões ou eventos.
CREATE VIEW public.vw_indicadores_base AS
 SELECT s.id,s.protocolo,s.criado_em,s.categoria,s.servico_codigo,s.situacao,
 EXISTS(SELECT 1 FROM public.pendencias p WHERE p.solicitacao_id=s.id AND p.resolvida_em IS NULL) AS tem_pendencia,
 (SELECT r.decisao FROM public.revisoes_humanas r JOIN public.dicionarios_resposta d ON d.id=r.dicionario_id
  WHERE r.solicitacao_id=s.id AND d.versao=s.versao_atual ORDER BY r.criado_em DESC,r.id DESC LIMIT 1) AS decisao_atual,
 (SELECT min(e.entregue_em) FROM public.entregas_respostas e JOIN public.revisoes_humanas r ON r.id=e.revisao_id
  WHERE r.solicitacao_id=s.id) AS primeira_entrega_em
 FROM public.solicitacoes s;
CREATE VIEW public.vw_indicadores_periodo AS
 SELECT date_trunc('day',criado_em AT TIME ZONE 'America/Cuiaba')::date AS dia,
 categoria,situacao,count(*) AS quantidade,
 count(*) FILTER(WHERE tem_pendencia) AS com_pendencia,
 count(*) FILTER(WHERE decisao_atual='aprovada') AS aprovadas,
 count(*) FILTER(WHERE decisao_atual='reprovada') AS reprovadas,
 count(*) FILTER(WHERE primeira_entrega_em>=criado_em) AS denominador_tempo,
 avg(extract(epoch FROM primeira_entrega_em-criado_em)) FILTER(WHERE primeira_entrega_em>=criado_em) AS tempo_medio_segundos
 FROM public.vw_indicadores_base GROUP BY 1,2,3;
CREATE VIEW public.vw_indicadores_categorias AS
 SELECT categoria,count(*) AS quantidade FROM public.vw_indicadores_base GROUP BY categoria;
CREATE VIEW public.vw_indicadores_situacoes AS
 SELECT situacao,count(*) AS quantidade FROM public.vw_indicadores_base GROUP BY situacao;
CREATE VIEW public.vw_indicadores_pendencias AS
 SELECT categoria,count(*) AS total_solicitacoes,count(*) FILTER(WHERE tem_pendencia) AS com_pendencia
 FROM public.vw_indicadores_base GROUP BY categoria;
CREATE VIEW public.vw_indicadores_decisoes AS
 SELECT categoria,coalesce(decisao_atual,'sem_revisao_atual') AS decisao,count(*) AS quantidade
 FROM public.vw_indicadores_base GROUP BY categoria,coalesce(decisao_atual,'sem_revisao_atual');

-- Não conceder acesso a todos os novos objetos implicitamente.
REVOKE ALL ON public.usuarios,public.extracoes_documentos,public.acervo_trechos,public.dicionario_fontes,public.pendencias,
 public.complementacoes,public.conversas,public.mensagens_chat,public.execucoes_agente,
 public.relatorios_gerenciais,public.revisoes_relatorios,public.entregas_respostas FROM PUBLIC;
-- Comentários breves das estruturas novas.
COMMENT ON TABLE public.schema_migrations IS 'Migrações aplicadas ao banco.';
COMMENT ON COLUMN public.schema_migrations.versao IS 'Identificador da migração aplicada.';
COMMENT ON COLUMN public.schema_migrations.aplicada_em IS 'Data e hora de aplicação da migração.';
COMMENT ON COLUMN public.schema_migrations.aplicada_por IS 'Usuário do banco que aplicou a migração.';
COMMENT ON TABLE public.usuarios IS 'Identidades e perfis autenticados pelo backend.';
COMMENT ON COLUMN public.usuarios.id IS 'Identificador do registro.';
COMMENT ON COLUMN public.usuarios.nome IS 'Nome.';
COMMENT ON COLUMN public.usuarios.perfil IS 'Perfil de acesso: cidadão, revisor, gestor ou administrador.';
COMMENT ON COLUMN public.usuarios.solicitante_id IS 'Solicitante vinculado.';
COMMENT ON COLUMN public.usuarios.ativo IS 'Indica usuário habilitado.';
COMMENT ON COLUMN public.usuarios.criado_em IS 'Data e hora de criação.';
COMMENT ON TABLE public.extracoes_documentos IS 'Resultados rastreáveis da extração de anexos pessoais.';
COMMENT ON COLUMN public.extracoes_documentos.id IS 'Identificador do registro.';
COMMENT ON COLUMN public.extracoes_documentos.anexo_id IS 'Anexo de origem da extração.';
COMMENT ON COLUMN public.extracoes_documentos.versao IS 'Versão do resultado de extração.';
COMMENT ON COLUMN public.extracoes_documentos.metodo IS 'Método de extração ou transcrição.';
COMMENT ON COLUMN public.extracoes_documentos.pagina IS 'Página de origem.';
COMMENT ON COLUMN public.extracoes_documentos.linha IS 'Linha de origem.';
COMMENT ON COLUMN public.extracoes_documentos.aba IS 'Aba da planilha de origem.';
COMMENT ON COLUMN public.extracoes_documentos.referencia_origem IS 'Localização do conteúdo no arquivo original.';
COMMENT ON COLUMN public.extracoes_documentos.texto_extraido IS 'Texto obtido na extração.';
COMMENT ON COLUMN public.extracoes_documentos.dados_estruturados IS 'Campos extraídos em JSON.';
COMMENT ON COLUMN public.extracoes_documentos.inconsistencias IS 'Problemas encontrados na validação, em JSON.';
COMMENT ON COLUMN public.extracoes_documentos.versao_esquema IS 'Versão do contrato de dados utilizado.';
COMMENT ON COLUMN public.extracoes_documentos.ferramenta IS 'Ferramenta utilizada.';
COMMENT ON COLUMN public.extracoes_documentos.modelo IS 'Modelo de IA utilizado.';
COMMENT ON COLUMN public.extracoes_documentos.criado_em IS 'Data e hora de criação.';
COMMENT ON TABLE public.acervo_trechos IS 'Chunks derivados do acervo existente, sem embeddings.';
COMMENT ON COLUMN public.acervo_trechos.id IS 'Identificador do registro.';
COMMENT ON COLUMN public.acervo_trechos.elemento_id IS 'Elemento documental existente que originou o trecho.';
COMMENT ON COLUMN public.acervo_trechos.ordem IS 'Posição do chunk dentro do elemento documental.';
COMMENT ON COLUMN public.acervo_trechos.conteudo IS 'Conteúdo textual.';
COMMENT ON COLUMN public.acervo_trechos.pagina IS 'Página de origem.';
COMMENT ON COLUMN public.acervo_trechos.referencia_origem IS 'Localização do conteúdo no arquivo original.';
COMMENT ON COLUMN public.acervo_trechos.versao_segmentacao IS 'Versão da regra de divisão em trechos.';
COMMENT ON COLUMN public.acervo_trechos.criado_em IS 'Data e hora de criação.';
COMMENT ON TABLE public.dicionario_fontes IS 'Evidências institucionais utilizadas em cada versão de resposta.';
COMMENT ON COLUMN public.dicionario_fontes.dicionario_id IS 'Dicionário de resposta revisado.';
COMMENT ON COLUMN public.dicionario_fontes.trecho_id IS 'Trecho institucional vinculado.';
COMMENT ON COLUMN public.dicionario_fontes.pontuacao IS 'Pontuação da recuperação da fonte.';
COMMENT ON COLUMN public.dicionario_fontes.citacao IS 'Trecho citado como evidência.';
COMMENT ON TABLE public.pendencias IS 'Informações ou documentos pendentes por solicitação.';
COMMENT ON COLUMN public.pendencias.id IS 'Identificador do registro.';
COMMENT ON COLUMN public.pendencias.solicitacao_id IS 'Solicitação vinculada.';
COMMENT ON COLUMN public.pendencias.descricao IS 'Descrição.';
COMMENT ON COLUMN public.pendencias.campo IS 'Campo relacionado à pendência.';
COMMENT ON COLUMN public.pendencias.criada_em IS 'Data e hora de abertura.';
COMMENT ON COLUMN public.pendencias.resolvida_em IS 'Data e hora de resolução.';
COMMENT ON COLUMN public.pendencias.resolvida_por IS 'Usuário que resolveu a pendência.';
COMMENT ON COLUMN public.pendencias.resolucao IS 'Descrição da resolução.';
COMMENT ON TABLE public.complementacoes IS 'Informações adicionais enviadas durante o atendimento.';
COMMENT ON COLUMN public.complementacoes.id IS 'Identificador do registro.';
COMMENT ON COLUMN public.complementacoes.solicitacao_id IS 'Solicitação vinculada.';
COMMENT ON COLUMN public.complementacoes.autor_id IS 'Identificador do responsável pela ação.';
COMMENT ON COLUMN public.complementacoes.texto IS 'Informação complementar enviada.';
COMMENT ON COLUMN public.complementacoes.criado_em IS 'Data e hora de criação.';
COMMENT ON TABLE public.conversas IS 'Sessões de conversa pertencentes ao solicitante.';
COMMENT ON COLUMN public.conversas.id IS 'Identificador do registro.';
COMMENT ON COLUMN public.conversas.solicitante_id IS 'Solicitante vinculado.';
COMMENT ON COLUMN public.conversas.criado_em IS 'Data e hora de criação.';
COMMENT ON COLUMN public.conversas.encerrado_em IS 'Data e hora de encerramento.';
COMMENT ON TABLE public.mensagens_chat IS 'Mensagens e referências de cada conversa.';
COMMENT ON COLUMN public.mensagens_chat.id IS 'Identificador do registro.';
COMMENT ON COLUMN public.mensagens_chat.conversa_id IS 'Conversa à qual a mensagem pertence.';
COMMENT ON COLUMN public.mensagens_chat.papel IS 'Autor da mensagem: usuário, assistente ou humano.';
COMMENT ON COLUMN public.mensagens_chat.conteudo IS 'Conteúdo textual.';
COMMENT ON COLUMN public.mensagens_chat.fontes IS 'Referências utilizadas, em JSON.';
COMMENT ON COLUMN public.mensagens_chat.modelo IS 'Modelo de IA utilizado.';
COMMENT ON COLUMN public.mensagens_chat.versao_prompt IS 'Versão do prompt utilizado.';
COMMENT ON COLUMN public.mensagens_chat.criado_em IS 'Data e hora de criação.';
COMMENT ON TABLE public.execucoes_agente IS 'Controle de execução, limites e retomada do agente.';
COMMENT ON COLUMN public.execucoes_agente.id IS 'Identificador do registro.';
COMMENT ON COLUMN public.execucoes_agente.solicitacao_id IS 'Solicitação vinculada.';
COMMENT ON COLUMN public.execucoes_agente.chave_idempotencia IS 'Chave única para evitar execução duplicada.';
COMMENT ON COLUMN public.execucoes_agente.tarefa IS 'Atividade coordenada pelo agente.';
COMMENT ON COLUMN public.execucoes_agente.estado IS 'Estado da execução do agente.';
COMMENT ON COLUMN public.execucoes_agente.tentativa IS 'Número da tentativa.';
COMMENT ON COLUMN public.execucoes_agente.max_tentativas IS 'Limite de tentativas permitido.';
COMMENT ON COLUMN public.execucoes_agente.chamadas IS 'Quantidade de chamadas registradas.';
COMMENT ON COLUMN public.execucoes_agente.max_chamadas IS 'Limite de chamadas permitido.';
COMMENT ON COLUMN public.execucoes_agente.limite_segundos IS 'Tempo máximo previsto para execução, em segundos.';
COMMENT ON COLUMN public.execucoes_agente.checkpoint IS 'Estado salvo para retomar o processamento.';
COMMENT ON COLUMN public.execucoes_agente.erro IS 'Descrição do erro.';
COMMENT ON COLUMN public.execucoes_agente.iniciado_em IS 'Data e hora de início.';
COMMENT ON COLUMN public.execucoes_agente.atualizado_em IS 'Data e hora da última atualização.';
COMMENT ON COLUMN public.execucoes_agente.finalizado_em IS 'Data e hora de término.';
COMMENT ON TABLE public.relatorios_gerenciais IS 'Versões de relatórios, indicadores e filtros utilizados.';
COMMENT ON COLUMN public.relatorios_gerenciais.id IS 'Identificador do registro.';
COMMENT ON COLUMN public.relatorios_gerenciais.identificador IS 'Identificador lógico do relatório.';
COMMENT ON COLUMN public.relatorios_gerenciais.versao IS 'Número da versão do relatório.';
COMMENT ON COLUMN public.relatorios_gerenciais.periodo_inicio IS 'Início inclusivo do período analisado.';
COMMENT ON COLUMN public.relatorios_gerenciais.periodo_fim IS 'Fim exclusivo do período analisado.';
COMMENT ON COLUMN public.relatorios_gerenciais.filtros IS 'Filtros aplicados aos dados, em JSON.';
COMMENT ON COLUMN public.relatorios_gerenciais.versao_dados IS 'Referência da versão dos dados analisados.';
COMMENT ON COLUMN public.relatorios_gerenciais.indicadores IS 'Indicadores calculados usados no relatório, em JSON.';
COMMENT ON COLUMN public.relatorios_gerenciais.fontes IS 'Referências utilizadas, em JSON.';
COMMENT ON COLUMN public.relatorios_gerenciais.minuta IS 'Texto preliminar do relatório.';
COMMENT ON COLUMN public.relatorios_gerenciais.modelo IS 'Modelo de IA utilizado.';
COMMENT ON COLUMN public.relatorios_gerenciais.versao_prompt IS 'Versão do prompt utilizado.';
COMMENT ON COLUMN public.relatorios_gerenciais.criado_por IS 'Usuário que solicitou ou criou o relatório.';
COMMENT ON COLUMN public.relatorios_gerenciais.criado_em IS 'Data e hora de criação.';
COMMENT ON TABLE public.revisoes_relatorios IS 'Decisões humanas sobre relatórios gerenciais.';
COMMENT ON COLUMN public.revisoes_relatorios.id IS 'Identificador do registro.';
COMMENT ON COLUMN public.revisoes_relatorios.relatorio_id IS 'Versão do relatório submetida à revisão.';
COMMENT ON COLUMN public.revisoes_relatorios.decisao IS 'Decisão tomada na revisão.';
COMMENT ON COLUMN public.revisoes_relatorios.revisor_id IS 'Identificador do responsável pela revisão.';
COMMENT ON COLUMN public.revisoes_relatorios.justificativa IS 'Fundamentação da decisão.';
COMMENT ON COLUMN public.revisoes_relatorios.texto_revisado IS 'Texto final registrado na revisão gerencial.';
COMMENT ON COLUMN public.revisoes_relatorios.criado_em IS 'Data e hora de criação.';
COMMENT ON TABLE public.entregas_respostas IS 'Registro idempotente da entrega de respostas aprovadas.';
COMMENT ON COLUMN public.entregas_respostas.id IS 'Identificador do registro.';
COMMENT ON COLUMN public.entregas_respostas.revisao_id IS 'Revisão individual que autoriza a entrega.';
COMMENT ON COLUMN public.entregas_respostas.canal IS 'Canal de disponibilização da resposta.';
COMMENT ON COLUMN public.entregas_respostas.resposta_publica IS 'Texto aprovado que será mostrado ao solicitante.';
COMMENT ON COLUMN public.entregas_respostas.entregue_em IS 'Data e hora da entrega registrada.';
COMMENT ON COLUMN public.entregas_respostas.chave_idempotencia IS 'Chave única para evitar entrega repetida.';
COMMENT ON COLUMN public.solicitacoes.servico_codigo IS 'Serviço vinculado ao catálogo existente em analytics_gold.';
COMMENT ON COLUMN public.auditoria_eventos.execucao_id IS 'Execução do agente vinculada ao evento de auditoria.';
COMMIT;
