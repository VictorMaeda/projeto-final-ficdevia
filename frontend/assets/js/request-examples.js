// Dados inteiramente fictícios para testar o atendimento como cidadão.
export const requestExamples = [
  {
    id: 'SED01', title: 'Matrícula — estudante vindo de outra rede',
    purpose: 'Registro de pedido', beneficiary: 'other', student: 'Lucas Exemplo Oliveira', relationship: 'Mãe / pai',
    fields: { ano_letivo: '2027', municipio: 'Cuiabá', escola: 'Escola Demonstração Ipê', etapa: 'Ensino Fundamental', serie: '6º ano', turno: 'Matutino', data_nascimento: '2015-04-18', ingresso: 'Vindo de outra rede' },
    description: 'Gostaria de matricular meu filho no 6º ano em 2027. Ele estudava em uma escola municipal e estamos buscando uma unidade estadual em Cuiabá, de preferência no período da manhã. Como faço a solicitação e a confirmação? Dados fictícios para teste.',
  },
  {
    id: 'SED02', title: 'Transferência — mudança de município',
    purpose: 'Registro de pedido', beneficiary: 'other', student: 'Mariana Exemplo Santos', relationship: 'Responsável legal',
    fields: { ano_letivo: '2027', escola_origem: 'Escola Demonstração Ipê', municipio: 'Cuiabá', escola_destino: 'Escola Demonstração Sabiá', municipio_destino: 'Sinop', etapa: 'Ensino Médio', serie: '2º ano' },
    description: 'Nossa família vai se mudar de Cuiabá para Sinop e preciso transferir a estudante para cursar o 2º ano do Ensino Médio. Quero saber como solicitar os documentos na origem e confirmar o atendimento na escola de destino. Dados fictícios para teste.',
  },
  {
    id: 'SED03', title: 'Rematrícula — atualização cadastral',
    purpose: 'Registro de pedido', beneficiary: 'other', student: 'Pedro Exemplo Lima', relationship: 'Mãe / pai',
    fields: { ano_letivo: '2027', municipio: 'Várzea Grande', escola: 'Escola Demonstração Horizonte', serie: '8º ano', alteracoes: 'Atualização de endereço e do contato do responsável.' },
    description: 'Meu filho vai continuar na mesma escola em 2027. Mudamos de endereço e preciso atualizar o cadastro. Gostaria de confirmar como acompanhar a rematrícula e quais comprovantes a escola pode solicitar. Dados fictícios para teste.',
  },
  {
    id: 'SED04', title: 'Histórico escolar — solicitação para mim',
    purpose: 'Registro de pedido', beneficiary: 'self', student: '', relationship: '',
    fields: { municipio: 'Cuiabá', escola: 'Escola Demonstração Ipê', periodo: '2022 a 2024', etapa: 'Ensino Médio', situacao_escola: 'Em funcionamento' },
    description: 'Estudei na Escola Demonstração Ipê entre 2022 e 2024 e preciso solicitar meu histórico escolar para apresentar em um curso. Como faço o pedido e como posso acompanhar a emissão? Dados fictícios para teste.',
  },
  {
    id: 'SED05', title: 'Certificado — orientação sobre exame',
    purpose: 'Orientação', beneficiary: 'self', student: '', relationship: '',
    fields: { via: 'ENCCEJA / outro exame', municipio: 'Rondonópolis', escola: 'Instituição certificadora de demonstração', ano_conclusao: '2025', tipo_pedido: 'Primeira emissão' },
    description: 'Participei de um exame de certificação em 2025 e quero orientação sobre a primeira emissão do certificado. Preciso saber como identificar a instituição responsável e apresentar o resultado para conferência. Dados fictícios para teste.',
    files: [{ name: 'resultado-exame-ficticio.txt', type: 'text/plain', content: 'DOCUMENTO FICTÍCIO PARA TESTE\nExame: exemplo de certificação\nAno: 2025\nEste arquivo não é um resultado oficial nem comprova aprovação.\n' }],
  },
  {
    id: 'SED06', title: 'Declaração — comprovação de frequência',
    purpose: 'Registro de pedido', beneficiary: 'other', student: 'Júlia Exemplo Costa', relationship: 'Responsável legal',
    fields: { tipo_declaracao: 'Frequência', municipio: 'Cáceres', escola: 'Escola Demonstração Pantanal', periodo: 'Segundo semestre de 2026', finalidade: 'Apresentação em atividade extracurricular de demonstração.' },
    description: 'Preciso de uma declaração de frequência da estudante referente ao segundo semestre de 2026. Gostaria de saber como solicitar à escola e informar a finalidade do documento. Dados fictícios para teste.',
  },
  {
    id: 'SED07', title: 'Localização de escolas — busca por bairro',
    purpose: 'Orientação', beneficiary: 'other', student: 'Rafael Exemplo Alves', relationship: 'Mãe / pai',
    fields: { municipio: 'Cuiabá', etapa: 'Ensino Médio', bairro: 'Jardim das Flores' },
    description: 'Estou procurando uma escola estadual que ofereça Ensino Médio no bairro Jardim das Flores, em Cuiabá, ou nas proximidades. Como consultar as unidades e confirmar os turnos e a disponibilidade de atendimento? Dados fictícios para teste.',
  },
  {
    id: 'SED08', title: 'EJA — retorno aos estudos à noite',
    purpose: 'Orientação', beneficiary: 'self', student: '', relationship: '',
    fields: { objetivo: 'Estudar na EJA', municipio: 'Cuiabá', etapa: 'EJA Médio', data_nascimento: '1997-08-22', ultima_etapa: 'Ensino Fundamental concluído', escola: 'Escola Demonstração Cerrado', turno: 'Noturno' },
    description: 'Quero voltar a estudar pela EJA e concluir o Ensino Médio. Trabalho durante o dia e procuro uma turma noturna em Cuiabá. Como posso confirmar a oferta e as condições de ingresso? Dados fictícios para teste.',
  },
  {
    id: 'SED09', title: 'Educação Especial — apoio educacional',
    purpose: 'Orientação', beneficiary: 'other', student: 'Beatriz Exemplo Souza', relationship: 'Mãe / pai',
    fields: { tipo_apoio: 'Atendimento educacional especializado', municipio: 'Cuiabá', escola: 'Escola Demonstração Ipê', etapa: 'Ensino Fundamental', apoio: 'Orientação sobre apoio pedagógico e acesso ao atendimento educacional especializado.' },
    description: 'Gostaria de entender como conversar com a escola sobre apoio pedagógico e atendimento educacional especializado para minha filha. Qual equipe deve nos orientar e como registrar essa necessidade? Dados fictícios para teste.',
  },
  {
    id: 'SED10', title: 'Documentação — conferência com anexos fictícios',
    purpose: 'Conferência de documentos', beneficiary: 'other', student: 'Gabriel Exemplo Rocha', relationship: 'Responsável legal',
    fields: { ano_letivo: '2027', municipio: 'Várzea Grande', etapa: 'Ensino Fundamental', serie: '7º ano', data_nascimento: '2014-03-12', situacao: 'Transferência' },
    description: 'Estou organizando a documentação para a transferência do estudante ao 7º ano em 2027. Anexei arquivos fictícios para testar o envio e gostaria de orientação sobre quais itens do checklist se aplicam ao caso. Dados fictícios para teste.',
    files: [
      { name: 'checklist-matricula-ficticio.json', type: 'application/json', content: JSON.stringify({ ficticio: true, finalidade: 'Teste de envio de documentos para matrícula', estudante: 'Gabriel Exemplo Rocha', ano_letivo: 2027, itens: ['Identificação de demonstração', 'Registro escolar de demonstração'] }, null, 2) },
      { name: 'comprovante-ficticio.txt', type: 'text/plain', content: 'DOCUMENTO FICTÍCIO PARA TESTE\nEstudante: Gabriel Exemplo Rocha\nMunicípio: Várzea Grande\nEste arquivo serve apenas para testar anexos e não é um comprovante oficial.\n' },
    ],
  },
];
