# Guia de integração RF08

## Contratos disponíveis

`engenharia_dados/relatorios/contratos_indicadores.py` define:

- `PeriodoIndicadores`, com início e fim validados;
- `FiltrosIndicadores`, com categorias, situações e canais;
- `SnapshotIndicadores`, que preserva indicadores, denominadores, versão dos dados, período, filtros, estado, revisão, motivo e batch;
- `EstadoIndicadores.COMPLETO` e `EstadoIndicadores.AUSENTE`;
- `MinutaGerencial`, que referencia exatamente um snapshot, texto, limitações e sinalização de revisão.

Os objetos são imutáveis e validam JSON canônico. Snapshot completo exige indicadores calculados; snapshot ausente exige revisão e motivo. Denominadores podem conter zero e não devem ser substituídos por valores inventados.

## Adaptação Gold

`adaptar_metricas_gold()` recebe registros Gold já calculados, valida os campos reais de `FatoSolicitacaoMetrica`, normaliza `data_ref` para ISO, ordena registros por chave documental e produz `SnapshotIndicadores`. Não calcula métricas, não consulta banco e não interpreta causalidade. Registros vazios produzem estado ausente com revisão.

As pré-condições são importantes: a origem deve fornecer registros Gold tipados e campos completos. A validação de tipos escalares e de pertencimento da data ao período deve ser garantida pela camada produtora antes do adaptador.

## Apresentação

`apresentar_minuta_gerencial()` produz `ApresentacaoMinuta`, preservando período, filtros, versão, texto, denominadores e limitações. Ordena apenas as chaves de indicadores e denominadores; não ordena por valor, não recalcula métricas e não cria tendências ou causalidade. A revisão é propagada quando a minuta ou o snapshot a exigem, e o motivo do snapshot ausente é preservado.

Essa apresentação é uma projeção determinística para consumo posterior. Ela não é dashboard, não chama LLM e não substitui revisão humana.

## Dashboard e integração externa

As visualizações discutidas pela equipe são solicitações por situação, solicitações por serviço e distribuição do tempo de resolução. Apache Superset e HTML/Live Server foram comunicados como escolhas de desenvolvimento, mas a integração do dashboard não está implementada nesta branch. A disponibilidade de campos para cada visualização, especialmente distribuição individual de tempos, precisa ser alinhada com o responsável pelos dados.

Uma segunda visão de ranking de escolas e índices educacionais foi mencionada como possibilidade e não deve ser tratada como requisito aprovado.

## Limites

Os contratos preservam indicadores efetivamente calculados e suas limitações. Não geram números, não inferem causalidade e não transformam tempo médio em distribuição individual. A geração textual final, revisão semântica de alegações e apresentação ao usuário pertencem às camadas de aplicação e agente que ainda precisam ser integradas.
