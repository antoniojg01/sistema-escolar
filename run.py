#!/usr/bin/env python3
"""
Script de inicialização do Sistema de Gestão Escolar - SIGE
"""

import os
import sys
import subprocess

def main():
    """Função principal para executar o sistema"""

    print("🎓 Sistema de Gestão Escolar - SIGE")
    print("=" * 50)

    # Verificar se as dependências estão instaladas
    try:
        import streamlit
        import firebase_admin
        import pandas
        print("✅ Dependências verificadas com sucesso!")
    except ImportError as e:
        print(f"❌ Dependência faltando: {e}")
        print("Execute: pip install -r requirements.txt")
        sys.exit(1)

    # Verificar se o arquivo de credenciais existe
    cred_path = os.getenv('FIREBASE_CREDENTIALS_PATH', 'firebase-credentials.json')
    if not os.path.exists(cred_path):
        print("⚠️  Arquivo de credenciais do Firebase não encontrado!")
        print(f"   Esperado: {cred_path}")
        print("   Usando modo de desenvolvimento local...")
        print("   📝 Os dados serão armazenados apenas na memória da sessão.")
        print("   🔧 Para persistência real, configure as credenciais do Firebase.")
        print()

    print("\n🚀 Iniciando o sistema...")
    print("📱 A aplicação será aberta no navegador")
    print("🔗 URL: http://localhost:8501")
    print("\nPara parar o servidor, pressione Ctrl+C no terminal")
    print("=" * 50)

    # Executar o Streamlit
    try:
        subprocess.run([
            sys.executable, "-m", "streamlit", "run", "app.py",
            "--server.headless", "false",
            "--server.port", "8501"
        ], check=True)
    except KeyboardInterrupt:
        print("\n\n👋 Sistema encerrado pelo usuário")
    except subprocess.CalledProcessError as e:
        print(f"\n❌ Erro ao executar o sistema: {e}")
        sys.exit(1)

if __name__ == "__main__":
    main()