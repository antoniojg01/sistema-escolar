# 🎓 Sistema de Gestão Escolar - SIGE

Sistema web de gerenciamento escolar desenvolvido com Streamlit e Firebase/Firestore.

## 📋 Pré-requisitos

- Python 3.8 ou superior
- Conta Google/Firebase
- Projeto Firebase configurado

## 🚀 Instalação

1. **Clone ou baixe o projeto**
   ```bash
   cd "d:\projetos\sistema escolar"
   ```

2. **Instale as dependências**
   ```bash
   pip install -r requirements.txt
   ```

3. **Configure o Firebase**

   a. Acesse o [Firebase Console](https://console.firebase.google.com/)

   b. Crie um novo projeto ou use um existente

   c. Ative o Firestore Database:
      - Vá para "Firestore Database" no menu lateral
      - Clique em "Criar banco de dados"
      - Escolha "Iniciar no modo de produção" ou "Iniciar no modo de teste"
      - Selecione uma localização para o banco de dados

   d. Configure as regras de segurança (Firestore Rules):
      ```javascript
      rules_version = '2';
      service cloud.firestore {
        match /databases/{database}/documents {
          // Permitir leitura/escrita para usuários autenticados
          match /{document=**} {
            allow read, write: if request.auth != null;
          }
        }
      }
      ```

   e. Vá em Configurações do Projeto > Contas de serviço

   f. Clique em "Gerar nova chave privada" (botão no final da página)

   g. Baixe o arquivo JSON de credenciais

   h. Renomeie o arquivo para `firebase-credentials.json` e coloque na pasta do projeto

   i. **IMPORTANTE:** Adicione o arquivo `firebase-credentials.json` ao `.gitignore` para não subir credenciais para o repositório!

4. **Configure as credenciais (Opcional)**

   Se preferir usar variável de ambiente ao invés de arquivo:

   ```bash
   set FIREBASE_CREDENTIALS_PATH=caminho/para/seu/firebase-credentials.json
   ```

   Ou edite o arquivo `firebase_config.py` para apontar para seu arquivo de credenciais.

## ▶️ Executando o Sistema

### Opção 1: Script de Inicialização (Recomendado)
```bash
python run.py
```

### Opção 2: Comando Direto
```bash
streamlit run app.py
```

O sistema será aberto no navegador padrão em `http://localhost:8501`.

## 👥 Usuários de Teste

O sistema é inicializado automaticamente com usuários de teste:

| Tipo | Usuário | Senha |
|------|---------|-------|
| Super Usuário | `admin` | `admin123` |
| Secretaria | `secretaria01` | `sec123` |
| Diretoria | `diretor01` | `dir123` |
| Professor | `prof01` | `prof123` |
| Aluno | `aluno01` | `aluno123` |
| Funcionário | `func01` | `func123` |

## 🏗️ Funcionalidades Implementadas

### ✅ Super Usuário
- ✅ Gerenciamento completo de usuários (adicionar, editar, remover, listar)
- ✅ Dashboard administrativo com estatísticas
- ✅ Backup do sistema (simulado)

### 🚧 Em Desenvolvimento
- Gerenciamento de alunos
- Gerenciamento de professores
- Gerenciamento de turmas
- Relatórios
- Funcionalidades específicas de cada tipo de usuário

## 🛠️ Tecnologias Utilizadas

- **Frontend/Web**: Streamlit
- **Backend/Database**: Firebase/Firestore
- **Linguagem**: Python 3.8+
- **Bibliotecas**: pandas, firebase-admin

## � Migração de Dados (Google Sheets → Firebase)

Se você já tem dados em uma planilha Google Sheets, siga estes passos para migrar:

### 1. Preparar Credenciais do Google

a. Acesse o [Google Cloud Console](https://console.cloud.google.com/)

b. Crie um novo projeto ou selecione um existente

c. Ative a Google Sheets API:
   - Vá para "APIs e Serviços" > "Biblioteca"
   - Procure por "Google Sheets API" e ative

d. Crie credenciais:
   - Vá para "APIs e Serviços" > "Credenciais"
   - Clique em "Criar credenciais" > "Conta de serviço"
   - Dê um nome e descrição
   - Clique em "Criar e continuar"
   - Na seção "Conceder acesso", adicione o papel "Editor"
   - Clique em "Concluído"
   - Na lista de contas de serviço, clique na conta criada
   - Vá para "Chaves" > "Adicionar chave" > "Criar nova chave" > JSON
   - Salve o arquivo como `google-credentials.json` na raiz do projeto

e. Compartilhe a planilha com a conta de serviço:
   - Abra sua planilha Google Sheets
   - Clique em "Compartilhar"
   - Cole o email da conta de serviço (termina com @your-project.iam.gserviceaccount.com)
   - Dê permissão de "Editor"

### 2. Configurar o Script de Migração

a. Edite o arquivo `migration.py`:
   ```python
   SHEET_URL = "https://docs.google.com/spreadsheets/d/SEU_SPREADSHEET_ID/edit"
   ```

b. Certifique-se de que suas abas na planilha têm estes nomes:
   - `Usuarios`
   - `Alunos`
   - `Professores`

c. Formato esperado das colunas (exemplo para Usuarios):
   ```
   username | password_hash | tipo | nome_completo | email | telefone | cpf | data_cadastro | ultimo_acesso | ativo
   ```

### 3. Executar Migração

```bash
python migration.py
```

### 4. Verificar Dados

Após a migração, verifique no Firebase Console se os dados foram importados corretamente.

## �📁 Estrutura do Projeto

```
sistema-escolar/
├── app.py                 # Aplicação principal Streamlit
├── firebase_config.py     # Configuração do Firebase
├── requirements.txt       # Dependências Python
├── firebase-credentials.json  # Credenciais Firebase (não versionado)
└── README.md             # Este arquivo
```

## 🔒 Segurança

- Senhas criptografadas com SHA-256
- Controle de acesso por tipo de usuário
- Sessões gerenciadas pelo Streamlit
- Dados armazenados no Firestore

## 📈 Próximos Passos

1. Implementar gerenciamento de alunos
2. Sistema de turmas e matrículas
3. Lançamento de notas e frequência
4. Relatórios e dashboards
5. Sistema de comunicados
6. Calendário escolar
7. Gestão financeira

## 🤝 Contribuição

Para contribuir com o desenvolvimento:

1. Faça um fork do projeto
2. Crie uma branch para sua feature (`git checkout -b feature/nova-funcionalidade`)
3. Commit suas mudanças (`git commit -am 'Adiciona nova funcionalidade'`)
4. Push para a branch (`git push origin feature/nova-funcionalidade`)
5. Abra um Pull Request

## 📄 Licença

Este projeto é distribuído sob a licença MIT. Veja o arquivo `LICENSE` para mais detalhes.

---

**Desenvolvido com ❤️ para a comunidade educacional**