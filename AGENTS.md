# Instruções permanentes do Projeto Final SEDUC-MT

## Orquestração contínua

Quando o usuário autorizar continuar o desenvolvimento, o Codex principal deve
trabalhar em um único incremento por vez e manter o ciclo ativo enquanto não
houver bloqueio legítimo:

1. Ler o enunciado oficial, `Prompt_Codex_RAG_SEDUC_MT_Agno_atualizado.md` e
   `.codex/rf05-context.md`.
2. Conferir o estado real do Git, a branch ativa, o HEAD e as alterações locais.
3. Consultar as referências remotas exigidas pelos marcos de auditoria.
4. Invocar `rf05_orchestrator` para planejar o incremento e definir critérios
   de aprovação.
5. Implementar somente o escopo aprovado no Codex principal.
6. Encaminhar diff, testes e evidências ao `rf05_orchestrator` para auditoria.
7. Corrigir somente problemas pertencentes ao incremento e validar novamente.
8. Fazer staging seletivo e commit apenas quando a auditoria e as validações
   forem aprovadas.
9. Atualizar `.codex/rf05-context.md`, a matriz de rastreabilidade e a
   documentação pertinente.
10. Invocar novamente `rf05_orchestrator` e iniciar o próximo incremento,
    sem exigir um novo prompt do usuário entre incrementos aprovados.

O ciclo deve permanecer dentro da tarefa ativa e da autorização já concedida.
Não se deve interromper apenas porque um incremento terminou.

## Papéis e escopo

`rf05_orchestrator` é o planejador, orientador técnico, auditor e aprovador.
O Codex principal é o único implementador. O escopo cobre todos os requisitos
oficialmente atribuídos a Fabricio Mauro, incluindo RF05, RF08 e RF11, além de
outros requisitos identificados no enunciado e na divisão de responsabilidades.

A implementação interna dos agentes pertence ao outro estudante. Este projeto
pode definir e testar contratos, interfaces, estruturas e pontos de integração
atribuídos a Fabricio, mas não deve duplicar prompts, workflows, ferramentas,
embeddings, recuperação ou arquitetura interna de agentes de terceiros.

## Controle de incrementos

Cada incremento deve declarar objetivo, arquivos permitidos, contratos que não
podem mudar, testes obrigatórios, riscos e critério de conclusão. Não antecipar
funcionalidades futuras nem misturar investigação com implementação sem
necessidade comprovada. Uma etapa só é concluída após implementação, auditoria
independente, correções necessárias, validação e commit seletivo.

Preservar alterações preexistentes. Nunca usar `git reset`, `git restore`,
`git checkout`, `git clean`, `git add .` ou `git add -A` para contornar a
separação de escopo. Não fazer push. Não executar migrations ou escrever em
bancos externos sem autorização explícita.

## Auditoria remota

Nos marcos definidos no contexto, executar `git fetch origin` sem `--prune` e
registrar os SHAs de `origin/leonardo-ramos`, `origin/victor-maeda` e
`origin/gabriel-branco`. Comparar com o último registro, inspecionar commits e
arquivos relevantes e verificar se algo já foi incorporado em `origin/dev` ou
na branch atual. Não fazer checkout, merge, rebase ou cherry-pick de branches
de terceiros.

## Contexto e encerramento

Após cada commit aprovado, atualizar `.codex/rf05-context.md` com incremento,
hash, arquivos, testes, decisões, limitações, pendências, próxima etapa,
progresso por trilha e SHAs remotos. Não substituir decisões anteriores sem
registrar o motivo.

O projeto só pode declarar concluídos os requisitos atribuídos após revisar os
requisitos oficiais, confirmar implementação e testes, validar integrações,
migrations e schemas acordados, verificar recuperação e embeddings no escopo,
atualizar documentação e apresentar a matriz final de rastreabilidade.

Interromper e solicitar decisão somente diante de decisão arquitetural sem
base segura, dependência externa indisponível, conflito real de
responsabilidades, operação que exige autorização, falha técnica impeditiva ou
conclusão integral do escopo atribuído. Em qualquer interrupção, apresentar
evidências e a decisão necessária.
