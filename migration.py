import gspread
import json
import firebase_admin
from firebase_admin import credentials, db
from oauth2client.service_account import ServiceAccountCredentials
import pandas as pd

def initialize_firebase():
    """Inicializa Firebase com credenciais reais"""
    try:
        # Carrega credenciais do Firebase
        with open('firebase-credentials.json', 'r') as f:
            creds_dict = json.load(f)

        cred = credentials.Certificate(creds_dict)
        firebase_admin.initialize_app(cred, {
            'databaseURL': 'https://banco-de-dados-ce-default-rtdb.firebaseio.com/'
        })
        ref = db.reference()
        print("✅ Firebase conectado com sucesso!")
        return ref
    except Exception as e:
        print(f"❌ Erro ao inicializar Firebase: {e}")
        return None

def connect_google_sheets(sheet_url, credentials_file='google-credentials.json'):
    """Conecta ao Google Sheets"""
    try:
        scope = ['https://spreadsheets.google.com/feeds',
                 'https://www.googleapis.com/auth/drive']

        creds = ServiceAccountCredentials.from_json_keyfile_name(credentials_file, scope)
        client = gspread.authorize(creds)

        # Extrai o ID da planilha da URL
        sheet_id = sheet_url.split('/')[5]
        spreadsheet = client.open_by_key(sheet_id)

        print("✅ Conectado ao Google Sheets com sucesso!")
        return spreadsheet
    except Exception as e:
        print(f"❌ Erro ao conectar Google Sheets: {e}")
        return None

def migrate_usuarios(ref, spreadsheet):
    """Migra usuários da planilha para Realtime Database"""
    try:
        # Assume que há uma aba chamada 'Usuarios'
        sheet = spreadsheet.worksheet('Usuarios')
        data = sheet.get_all_records()

        usuarios_ref = ref.child('usuarios')

        for user_data in data:
            # Converte dados da planilha para o formato do sistema
            usuario = {
                'username': user_data.get('username', ''),
                'password_hash': user_data.get('password_hash', ''),  # Já deve estar hasheado
                'tipo': user_data.get('tipo', 'ALUNO'),
                'nome_completo': user_data.get('nome_completo', ''),
                'email': user_data.get('email', ''),
                'telefone': user_data.get('telefone', ''),
                'cpf': user_data.get('cpf', ''),
                'data_cadastro': user_data.get('data_cadastro', ''),
                'ultimo_acesso': user_data.get('ultimo_acesso'),
                'ativo': user_data.get('ativo', True)
            }

            # Remove campos vazios
            usuario = {k: v for k, v in usuario.items() if v != ''}

            # Salva no Realtime Database
            usuarios_ref.child(user_data['username']).set(usuario)
            print(f"✅ Usuário {user_data['username']} migrado")

    except Exception as e:
        print(f"❌ Erro ao migrar usuários: {e}")

def migrate_alunos(ref, spreadsheet):
    """Migra alunos da planilha para Realtime Database"""
    try:
        sheet = spreadsheet.worksheet('Alunos')
        data = sheet.get_all_records()

        alunos_ref = ref.child('alunos')

        for aluno_data in data:
            aluno = {
                'matricula': aluno_data.get('matricula', ''),
                'nome_completo': aluno_data.get('nome_completo', ''),
                'data_nascimento': aluno_data.get('data_nascimento', ''),
                'serie': aluno_data.get('serie', ''),
                'turma': aluno_data.get('turma', ''),
                'responsavel': aluno_data.get('responsavel', ''),
                'telefone_responsavel': aluno_data.get('telefone_responsavel', ''),
                'endereco': aluno_data.get('endereco', ''),
                'status': aluno_data.get('status', 'ATIVO')
            }

            aluno = {k: v for k, v in aluno.items() if v != ''}
            alunos_ref.child(aluno_data['matricula']).set(aluno)
            print(f"✅ Aluno {aluno_data['matricula']} migrado")

    except Exception as e:
        print(f"❌ Erro ao migrar alunos: {e}")

def migrate_professores(ref, spreadsheet):
    """Migra professores da planilha para Realtime Database"""
    try:
        sheet = spreadsheet.worksheet('Professores')
        data = sheet.get_all_records()

        prof_ref = ref.child('professores')

        for prof_data in data:
            professor = {
                'matricula': prof_data.get('matricula', ''),
                'nome_completo': prof_data.get('nome_completo', ''),
                'disciplina': prof_data.get('disciplina', ''),
                'carga_horaria': prof_data.get('carga_horaria', 0),
                'email': prof_data.get('email', ''),
                'telefone': prof_data.get('telefone', ''),
                'status': prof_data.get('status', 'ATIVO')
            }

            professor = {k: v for k, v in professor.items() if v != ''}
            prof_ref.child(prof_data['matricula']).set(professor)
            print(f"✅ Professor {prof_data['matricula']} migrado")

    except Exception as e:
        print(f"❌ Erro ao migrar professores: {e}")

def main():
    """Função principal de migração"""
    print("🚀 Iniciando migração de dados...")

    # URLs e arquivos de configuração
    SHEET_URL = "SUA_URL_AQUI"  # Substitua pela URL da sua planilha
    GOOGLE_CREDS = "google-credentials.json"  # Arquivo de credenciais do Google
    FIREBASE_CREDS = "firebase-credentials.json"

    # Verifica se os arquivos existem
    import os
    if not os.path.exists(GOOGLE_CREDS):
        print(f"❌ Arquivo {GOOGLE_CREDS} não encontrado!")
        print("📝 Crie credenciais do Google Cloud Console")
        return

    if not os.path.exists(FIREBASE_CREDS):
        print(f"❌ Arquivo {FIREBASE_CREDS} não encontrado!")
        print("📝 Baixe as credenciais do Firebase Console")
        return

    # Inicializa conexões
    db = initialize_firebase()
    if not db:
        return

    spreadsheet = connect_google_sheets(SHEET_URL, GOOGLE_CREDS)
    if not spreadsheet:
        return

    # Executa migrações
    print("\n📊 Migrando usuários...")
    migrate_usuarios(db, spreadsheet)

    print("\n👨‍🎓 Migrando alunos...")
    migrate_alunos(db, spreadsheet)

    print("\n👨‍🏫 Migrando professores...")
    migrate_professores(db, spreadsheet)

    print("\n✅ Migração concluída!")

if __name__ == "__main__":
    main()