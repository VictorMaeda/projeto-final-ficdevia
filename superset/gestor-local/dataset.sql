WITH faixas(ordem, rotulo) AS (
    VALUES (1, '1 · Até 24 h'), (2, '2 · De 24 a 48 h'), (3, '3 · De 48 a 72 h'),
           (4, '4 · De 72 h a 7 dias'), (5, '5 · Mais de 7 dias')
), pedidos AS (
    SELECT
        CASE v.situacao
            WHEN 'recebida' THEN 'Recebida'
            WHEN 'em_processamento' THEN 'Em processamento'
            WHEN 'aguardando_revisao' THEN 'Aguardando revisão'
            WHEN 'aguardando_complementacao' THEN 'Aguardando complementação'
            WHEN 'erro_processamento' THEN 'Erro de processamento'
            WHEN 'aprovada' THEN 'Aprovada'
            WHEN 'reprovada' THEN 'Reprovada'
            WHEN 'em_correcao' THEN 'Em correção'
            WHEN 'respondida' THEN 'Respondida'
            ELSE COALESCE(NULLIF(v.situacao, ''), 'Sem situação')
        END AS situacao_atual,
        CASE
            WHEN NULLIF(BTRIM(v.servico_codigo), '') IS NULL THEN 'Sem serviço vinculado'
            ELSE COALESCE(NULLIF(BTRIM(d.nome), ''), 'Serviço sem nome no catálogo')
        END AS servico,
        (v.criado_em AT TIME ZONE 'America/Cuiaba')::date AS dia_recebimento,
        EXTRACT(EPOCH FROM COALESCE(
            CASE WHEN v.primeira_entrega_em >= v.criado_em THEN v.primeira_entrega_em END,
            historico.respondida_em
        ) - v.criado_em) / 3600 AS horas_ate_entrega
    FROM public.vw_indicadores_base v
    LEFT JOIN analytics_gold.dim_servico_seduc d ON d.codigo = v.servico_codigo
    LEFT JOIN LATERAL (
        SELECT MIN(h.criado_em) AS respondida_em
        FROM public.historico_estados h
        WHERE h.solicitacao_id = v.id AND h.situacao_nova = 'respondida'
              AND h.criado_em >= v.criado_em
    ) historico ON v.situacao = 'respondida' AND
                   (v.primeira_entrega_em IS NULL OR v.primeira_entrega_em < v.criado_em)
), contagens AS (
    SELECT situacao_atual, servico, dia_recebimento,
           CASE
               WHEN horas_ate_entrega BETWEEN 0 AND 24 THEN 1
               WHEN horas_ate_entrega > 24 AND horas_ate_entrega <= 48 THEN 2
               WHEN horas_ate_entrega > 48 AND horas_ate_entrega <= 72 THEN 3
               WHEN horas_ate_entrega > 72 AND horas_ate_entrega <= 168 THEN 4
               WHEN horas_ate_entrega > 168 THEN 5
           END AS faixa,
           COUNT(*) AS quantidade
    FROM pedidos
    GROUP BY 1, 2, 3, 4
), grupos AS (
    SELECT DISTINCT situacao_atual, servico, dia_recebimento FROM contagens
), indicadores AS (
    SELECT g.situacao_atual, g.servico, g.dia_recebimento, f.rotulo AS faixa_tempo,
           COALESCE(c.quantidade, 0) AS quantidade
    FROM grupos g CROSS JOIN faixas f
    LEFT JOIN contagens c ON c.situacao_atual = g.situacao_atual AND c.servico = g.servico
                          AND c.dia_recebimento IS NOT DISTINCT FROM g.dia_recebimento AND c.faixa = f.ordem
    UNION ALL
    SELECT situacao_atual, servico, dia_recebimento, NULL AS faixa_tempo, quantidade
    FROM contagens WHERE faixa IS NULL
)
SELECT situacao_atual, servico, dia_recebimento, faixa_tempo, quantidade,
       TO_CHAR(dia_recebimento, 'YYYY') AS ano_recebimento,
       TO_CHAR(dia_recebimento, 'YYYY-MM') AS mes_recebimento
FROM indicadores
