# Engenharia de Dados - SEDUC-MT

Base inicial de dados, esquemas e persistencia do projeto.

## Como rodar os testes

```bash
cp .env.example .env
uv sync
uv run pytest
```

## Uso pelo portal web

O portal utiliza CodigoServico, SituacaoSolicitacao, DicionarioResposta, RespostaPublica, validar_transicao e exige_nova_versao deste pacote. O adaptador está em backend/integracao_dados.py e mantém o formato HTTP já utilizado pelas telas. Os modelos e repositórios SQL originais permanecem disponíveis sem mudanças.

A aplicação demonstrativa continua usando .local/demo.json. Importar os contratos não abre conexão nem cria tabelas. DATABASE_URL é a configuração do pacote SQL para quando o repositório definitivo for conectado ao portal.

A bateria de testes inclui contratos entre portal e dados e um fluxo com os repositórios SQL em SQLite temporário em memória; isso não define o banco de implantação.
