WITH escolas AS (
    SELECT f.ano_censo::text AS ano,
           COALESCE(NULLIF(BTRIM(e.no_municipio), ''), 'Município não informado') AS municipio,
           f.co_entidade AS escola,
           f.qt_mat_bas AS matriculas,
           f.qt_mat_fund AS fundamental,
           f.qt_mat_med AS medio,
           f.qt_mat_eja AS eja,
           f.qt_mat_esp AS especial,
           f.qt_doc_bas AS docentes
    FROM analytics_gold.fato_censo_escolar_mt AS f
    LEFT JOIN analytics_gold.dim_escola_mt AS e USING (co_entidade)
)
SELECT ano, municipio,
       COUNT(*) AS escolas,
       SUM(matriculas) AS matriculas,
       SUM(fundamental) AS fundamental,
       SUM(medio) AS medio,
       SUM(eja) AS eja,
       SUM(especial) AS especial,
       SUM(docentes) AS docentes
FROM escolas
GROUP BY ano, municipio
