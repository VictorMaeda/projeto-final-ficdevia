-- SEDUC: alinhamento de perfis, autenticacao real e campos do portal web no schema public.
-- Executar apos 001_base_sem_pgvector.sql e 002_pgvector_opcional.sql no banco seduc_dados.
BEGIN;
SET LOCAL lock_timeout = '10s';
SET LOCAL search_path = public, pg_catalog;
SELECT pg_advisory_xact_lock(73121003);

INSERT INTO public.schema_migrations(versao) VALUES ('003_perfis_autenticacao_portal');

-- 1. Perfis unificados (cidadao, servidor, admin) e credenciais de acesso em public.usuarios.
DO $$
DECLARE
    r record;
BEGIN
    FOR r IN
        SELECT conname
        FROM pg_constraint
        WHERE conrelid = 'public.usuarios'::regclass
          AND contype = 'c'
          AND pg_get_constraintdef(oid) LIKE '%perfil%'
          AND pg_get_constraintdef(oid) LIKE '%revisor%'
    LOOP
        EXECUTE format('ALTER TABLE public.usuarios DROP CONSTRAINT %I', r.conname);
    END LOOP;
END $$;

UPDATE public.usuarios SET perfil = 'servidor' WHERE perfil IN ('revisor', 'gestor');
UPDATE public.usuarios SET perfil = 'admin' WHERE perfil = 'administrador';
UPDATE public.solicitantes SET perfil = 'servidor' WHERE perfil IN ('revisor', 'gestor');
UPDATE public.solicitantes SET perfil = 'admin' WHERE perfil = 'administrador';

ALTER TABLE public.usuarios
    ADD CONSTRAINT ck_usuarios_perfil CHECK (perfil IN ('cidadao', 'servidor', 'admin'));

ALTER TABLE public.usuarios
    ADD COLUMN IF NOT EXISTS email varchar(200),
    ADD COLUMN IF NOT EXISTS telefone varchar(30),
    ADD COLUMN IF NOT EXISTS senha_hash text,
    ADD COLUMN IF NOT EXISTS criado_por varchar(100) REFERENCES public.usuarios(id);

CREATE UNIQUE INDEX IF NOT EXISTS uq_usuarios_email_lower
    ON public.usuarios (lower(email))
    WHERE email IS NOT NULL;

-- 2. Sessoes autenticadas persistentes (sobrevivem a reinicio do servidor).
CREATE TABLE IF NOT EXISTS public.sessoes_usuarios (
    token_hash varchar(64) PRIMARY KEY,
    usuario_id varchar(100) NOT NULL REFERENCES public.usuarios(id) ON DELETE CASCADE,
    criado_em timestamptz NOT NULL DEFAULT now(),
    expira_em timestamptz NOT NULL,
    revogado_em timestamptz
);
CREATE INDEX IF NOT EXISTS ix_sessoes_usuario_ativa
    ON public.sessoes_usuarios (usuario_id, expira_em)
    WHERE revogado_em IS NULL;

-- 3. Campos estruturados do formulario web em public.solicitacoes.
ALTER TABLE public.solicitacoes
    ADD COLUMN IF NOT EXISTS finalidade varchar(100) NOT NULL DEFAULT 'Orientação',
    ADD COLUMN IF NOT EXISTS estudante varchar(150),
    ADD COLUMN IF NOT EXISTS vinculo varchar(100),
    ADD COLUMN IF NOT EXISTS dados_formulario jsonb NOT NULL DEFAULT '{}'::jsonb,
    ADD COLUMN IF NOT EXISTS avaliacao integer CHECK (avaliacao IS NULL OR avaliacao BETWEEN 1 AND 5),
    ADD COLUMN IF NOT EXISTS encaminhada boolean NOT NULL DEFAULT false;

-- 4. Atualiza triggers de revisao e controle de estado para perfis (servidor, admin).
CREATE OR REPLACE FUNCTION public.validar_revisao_individual() RETURNS trigger LANGUAGE plpgsql AS $$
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
               AND perfil IN ('servidor','admin')) THEN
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

CREATE OR REPLACE FUNCTION public.validar_revisao_relatorio() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
 PERFORM 1 FROM public.relatorios_gerenciais WHERE id=NEW.relatorio_id FOR UPDATE;
 IF NOT EXISTS(SELECT 1 FROM public.usuarios WHERE id=NEW.revisor_id AND ativo
               AND perfil IN ('servidor','admin')) THEN
   RAISE EXCEPTION 'Revisão gerencial exige servidor ou admin ativo';
 END IF;
 RETURN NEW;
END $$;

CREATE OR REPLACE FUNCTION public.controlar_estado_solicitacao() RETURNS trigger LANGUAGE plpgsql AS $$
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
       WHEN 'recebida' THEN NEW.situacao IN ('em_processamento','aguardando_complementacao','erro_processamento')
       WHEN 'em_processamento' THEN NEW.situacao IN ('aguardando_revisao','aguardando_complementacao','erro_processamento')
       WHEN 'aguardando_complementacao' THEN NEW.situacao IN ('em_processamento','erro_processamento')
       WHEN 'erro_processamento' THEN NEW.situacao='em_processamento'
       WHEN 'aguardando_revisao' THEN NEW.situacao IN ('aprovada','reprovada','em_correcao','aguardando_complementacao')
       WHEN 'reprovada' THEN NEW.situacao IN ('em_correcao','em_processamento')
       WHEN 'em_correcao' THEN NEW.situacao='em_processamento'
       WHEN 'aprovada' THEN NEW.situacao IN ('respondida','em_processamento')
       WHEN 'respondida' THEN NEW.situacao IN ('em_correcao','em_processamento')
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

REVOKE ALL ON public.sessoes_usuarios FROM PUBLIC;

COMMENT ON COLUMN public.usuarios.email IS 'E-mail único usado para autenticação no portal.';
COMMENT ON COLUMN public.usuarios.telefone IS 'Telefone de contato opcional.';
COMMENT ON COLUMN public.usuarios.senha_hash IS 'Hash criptográfico da senha do usuário (nunca em texto puro).';
COMMENT ON COLUMN public.usuarios.criado_por IS 'Administrador responsável pela criação da conta, quando aplicável.';
COMMENT ON TABLE public.sessoes_usuarios IS 'Sessões autenticadas ativas do portal web.';
COMMENT ON COLUMN public.sessoes_usuarios.token_hash IS 'Hash SHA-256 do token de sessão enviado via cookie HttpOnly.';
COMMENT ON COLUMN public.sessoes_usuarios.usuario_id IS 'Usuário autenticado dono da sessão.';
COMMENT ON COLUMN public.sessoes_usuarios.expira_em IS 'Data e hora limite de validade da sessão.';
COMMENT ON COLUMN public.sessoes_usuarios.revogado_em IS 'Data e hora de encerramento explícito da sessão.';
COMMENT ON COLUMN public.solicitacoes.finalidade IS 'Finalidade do atendimento (Orientação, Registro de pedido ou Conferência de documentos).';
COMMENT ON COLUMN public.solicitacoes.estudante IS 'Nome do estudante relacionado ao pedido.';
COMMENT ON COLUMN public.solicitacoes.vinculo IS 'Vínculo do solicitante com o estudante.';
COMMENT ON COLUMN public.solicitacoes.dados_formulario IS 'Campos dinâmicos preenchidos no formulário do serviço, em JSONB.';
COMMENT ON COLUMN public.solicitacoes.avaliacao IS 'Nota de satisfação do cidadão (1 a 5) após entrega da resposta.';
COMMENT ON COLUMN public.solicitacoes.encaminhada IS 'Indica se a solicitação teve encaminhamento especializado excepcional.';
COMMIT;
