-- 008: Notificacoes individuais por usuario para progresso de demandas e revisoes

BEGIN;

CREATE TABLE IF NOT EXISTS public.notificacoes (
    id bigserial PRIMARY KEY,
    usuario_id varchar(100) NOT NULL REFERENCES public.usuarios(id) ON DELETE CASCADE,
    tipo varchar(40) NOT NULL,
    titulo varchar(200) NOT NULL,
    mensagem text NOT NULL,
    link varchar(255),
    protocolo varchar(64),
    lida_em timestamptz,
    criado_em timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS ix_notificacoes_usuario_criado
    ON public.notificacoes (usuario_id, criado_em DESC);

CREATE INDEX IF NOT EXISTS ix_notificacoes_usuario_nao_lida
    ON public.notificacoes (usuario_id)
    WHERE lida_em IS NULL;

INSERT INTO public.schema_migrations (versao)
VALUES ('008_notificacoes_usuario')
ON CONFLICT (versao) DO NOTHING;

COMMIT;
