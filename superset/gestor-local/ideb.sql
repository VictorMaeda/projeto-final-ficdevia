SELECT ano::text AS edicao,
       CASE etapa
           WHEN 'anos_iniciais' THEN 'Anos iniciais'
           WHEN 'anos_finais' THEN 'Anos finais'
           WHEN 'ensino_medio' THEN 'Ensino médio'
           ELSE etapa
       END AS etapa,
       COALESCE(NULLIF(BTRIM(no_municipio), ''), 'Município não informado') AS municipio,
       CONCAT(COALESCE(NULLIF(BTRIM(no_escola), ''), 'Escola sem nome'), ' · ', co_entidade) AS escola,
       ideb_observado AS ideb,
       meta_ideb AS meta,
       CASE
           WHEN ideb_observado IS NULL THEN 'Sem nota publicada'
           WHEN meta_ideb IS NULL THEN 'Sem meta publicada'
           WHEN ideb_observado >= meta_ideb THEN 'Meta atingida'
           ELSE 'Abaixo da meta'
       END AS situacao,
       (ideb_observado IS NOT NULL)::int AS com_nota,
       (ideb_observado IS NULL)::int AS sem_nota
FROM analytics_gold.fato_ideb_escola_mt
WHERE rede = 'Estadual'
