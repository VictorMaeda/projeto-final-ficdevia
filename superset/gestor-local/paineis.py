ATENDIMENTO = 'seduc-atendimento-gestor'
CENSO = 'seduc-censo-escolar'
IDEB = 'seduc-ideb'
PAINEIS_PUBLICOS = (ATENDIMENTO, CENSO, IDEB)
ORIGENS_LOCAIS = ('http://127.0.0.1:5500', 'http://127.0.0.1:8000', 'http://localhost:8000')
CATEGORICAL_SCHEMES = [{
    'id': 'seduc_mt',
    'label': 'SEDUC-MT',
    'description': 'Paleta institucional SEDUC-MT',
    'isDefault': True,
    'colors': [
        '#1B327B', '#007CBA', '#405B9F', '#286546', '#B79860',
        '#A94740', '#7B8EB5', '#604480', '#59C8EF', '#354987',
    ],
}]
