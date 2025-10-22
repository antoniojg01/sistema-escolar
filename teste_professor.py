import app
sistema = app.SistemaEscolar()

# Testar login como professor
print('Testando login como professor...')
login_sucesso = sistema.fazer_login('prof01', 'prof123')
print(f'Login bem-sucedido: {login_sucesso}')

if login_sucesso:
    usuario = sistema.usuario_logado
    print(f'Usuário logado: {usuario.nome_completo}')
    print(f'Tipo: {usuario.tipo}')

    # Verificar se o sistema professor está acessível
    print(f'Sistema professor inicializado: {sistema.sistema_professor is not None}')
    print(f'Turmas disponíveis: {list(sistema.sistema_professor.turmas_info.keys())}')
    print(f'Registros de presença: {len(sistema.sistema_professor.registros_presenca)}')
    print(f'Notas lançadas: {len(sistema.sistema_professor.notas_alunos)}')
    print(f'Planos de aula: {len(sistema.sistema_professor.planos_aula)}')
else:
    print('Falha no login!')