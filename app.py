import streamlit as st
import hashlib
import datetime
import json
import os
from typing import Dict, List, Optional, Tuple
import pandas as pd
from firebase_config import initialize_firebase
import firebase_admin
from firebase_admin import firestore
import random
from dataclasses import dataclass, asdict, field
from enum import Enum
import uuid

# ==================== CONFIGURAÇÕES INICIAIS ====================

# Inicializar Firebase
db = initialize_firebase()

# ==================== CLASSE DE GERENCIAMENTO DE USUÁRIOS ====================

class Usuario:
    """Classe base para todos os usuários do sistema"""

    def __init__(self, username: str, password: str, tipo: str, nome_completo: str,
                 email: str = "", telefone: str = "", cpf: str = ""):
        self.username = username
        self.password_hash = self._hash_password(password)
        self.tipo = tipo
        self.nome_completo = nome_completo
        self.email = email
        self.telefone = telefone
        self.cpf = cpf
        self.data_cadastro = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        self.ultimo_acesso = None
        self.ativo = True

    def _hash_password(self, password: str) -> str:
        """Criptografa a senha usando SHA-256"""
        return hashlib.sha256(password.encode()).hexdigest()

    def verificar_senha(self, password: str) -> bool:
        """Verifica se a senha está correta"""
        return self.password_hash == self._hash_password(password)

    def atualizar_ultimo_acesso(self):
        """Atualiza o timestamp do último acesso"""
        self.ultimo_acesso = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    def to_dict(self) -> dict:
        """Converte o usuário para dicionário"""
        return {
            'username': self.username,
            'password_hash': self.password_hash,
            'tipo': self.tipo,
            'nome_completo': self.nome_completo,
            'email': self.email,
            'telefone': self.telefone,
            'cpf': self.cpf,
            'data_cadastro': self.data_cadastro,
            'ultimo_acesso': self.ultimo_acesso,
            'ativo': self.ativo
        }

    @classmethod
    def from_dict(cls, data: dict) -> 'Usuario':
        """Cria um usuário a partir de um dicionário"""
        user = cls(
            username=data['username'],
            password='',  # A senha já está hasheada
            tipo=data['tipo'],
            nome_completo=data['nome_completo'],
            email=data.get('email', ''),
            telefone=data.get('telefone', ''),
            cpf=data.get('cpf', '')
        )
        user.password_hash = data['password_hash']
        user.data_cadastro = data['data_cadastro']
        user.ultimo_acesso = data.get('ultimo_acesso')
        user.ativo = data.get('ativo', True)
        return user

# ==================== SISTEMA DE GERENCIAMENTO ====================

class SistemaEscolar:
    """Sistema principal de gerenciamento escolar"""

    def __init__(self):
        self.db = db
        self.dados = GerenciadorDados(self.db)
        self.usuario_logado = None
        self.sessao_ativa = False
        self.sistema_diretoria = SistemaDiretoria()  # Instância do sistema da diretoria
        self.sistema_professor = SistemaProfessor()  # Instância do sistema do professor
        self.sistema_aluno = SistemaAluno()  # Instância do sistema do aluno
        self.sistema_funcionario = SistemaFuncionario()  # Instância do sistema do funcionário
        self.sistema_super_usuario = SistemaSuperUsuario()  # Instância do sistema do super usuário
        self.inicializar_sistema()

    def inicializar_sistema(self):
        """Inicializa o sistema com usuários padrão"""
        # Verificar se já existem usuários no Firestore
        usuarios_ref = self.db.collection('usuarios')
        usuarios = usuarios_ref.stream()

        if not list(usuarios):  # Se não há usuários, criar os padrão
            usuarios_padrao = [
                {
                    'username': 'admin',
                    'password': 'admin123',
                    'tipo': 'SUPER_USUARIO',
                    'nome_completo': 'Administrador do Sistema',
                    'email': 'admin@escola.com'
                },
                {
                    'username': 'secretaria01',
                    'password': 'sec123',
                    'tipo': 'SECRETARIA',
                    'nome_completo': 'Maria Silva',
                    'email': 'secretaria@escola.com'
                },
                {
                    'username': 'diretor01',
                    'password': 'dir123',
                    'tipo': 'DIRETORIA',
                    'nome_completo': 'João Santos',
                    'email': 'diretor@escola.com'
                },
                {
                    'username': 'prof01',
                    'password': 'prof123',
                    'tipo': 'PROFESSOR',
                    'nome_completo': 'Ana Costa',
                    'email': 'professor@escola.com'
                },
                {
                    'username': 'aluno01',
                    'password': 'aluno123',
                    'tipo': 'ALUNO',
                    'nome_completo': 'Pedro Oliveira',
                    'email': 'aluno@escola.com'
                },
                {
                    'username': 'func01',
                    'password': 'func123',
                    'tipo': 'FUNCIONARIO',
                    'nome_completo': 'Carlos Souza',
                    'email': 'funcionario@escola.com'
                }
            ]

            for user_data in usuarios_padrao:
                usuario = Usuario(**user_data)
                self.db.collection('usuarios').document(user_data['username']).set(usuario.to_dict())

    def fazer_login(self, username: str, password: str) -> bool:
        """Realiza o processo de login"""
        usuario_doc = self.db.collection('usuarios').document(username).get()

        if usuario_doc.exists:
            user_data = usuario_doc.to_dict()
            usuario = Usuario.from_dict(user_data)

            if usuario.verificar_senha(password):
                if usuario.ativo:
                    self.usuario_logado = usuario
                    self.sessao_ativa = True
                    usuario.atualizar_ultimo_acesso()
                    # Atualizar no Firestore
                    self.db.collection('usuarios').document(username).update({
                        'ultimo_acesso': usuario.ultimo_acesso
                    })
                    return True
                else:
                    st.error("❌ Usuário inativo. Contate o administrador.")
            else:
                st.error("❌ Senha incorreta!")
        else:
            st.error("❌ Usuário não encontrado!")

        return False

    def fazer_logout(self):
        """Realiza o logout do sistema"""
        self.usuario_logado = None
        self.sessao_ativa = False

    def get_usuarios(self) -> Dict[str, Usuario]:
        """Obtém todos os usuários do Firestore"""
        usuarios = {}
        usuarios_docs = self.db.collection('usuarios').stream()

        for doc in usuarios_docs:
            user_data = doc.to_dict()
            usuarios[doc.id] = Usuario.from_dict(user_data)

        return usuarios

    # ==================== MENUS POR TIPO DE USUÁRIO ====================

    def menu_super_usuario(self):
        """Menu exclusivo do super usuário - agora integrado com SistemaSuperUsuario"""
    # ...existing code...
        self.sistema_super_usuario.gerenciar_usuarios()

    def menu_secretaria(self):
        """Menu da secretaria"""
        st.sidebar.title("📋 Menu Secretaria")
        opcao = st.sidebar.selectbox(
            "Escolha uma opção:",
            ["📝 Matricular Aluno", "📄 Emitir Documentos", "📅 Gerenciar Calendário",
             "📞 Atendimento aos Pais", "📊 Relatórios de Matrículas"]
        )

        if opcao == "📝 Matricular Aluno":
            self.matricular_aluno()
        elif opcao == "📄 Emitir Documentos":
            self.emitir_documentos()
        elif opcao == "📅 Gerenciar Calendário":
            self.gerenciar_calendario()
        elif opcao == "📞 Atendimento aos Pais":
            self.atendimento_pais()
        elif opcao == "📊 Relatórios de Matrículas":
            self.relatorios_matriculas()

    def menu_diretoria(self):
        """Menu da diretoria - agora integrado com SistemaDiretoria"""
    # ...existing code...
        st.sidebar.title("🏫 Menu Diretoria")

        # Menu organizado por módulos
        st.sidebar.markdown("### 🕐 Controle de Ponto")
        if st.sidebar.button("🕐 Controle de Ponto", use_container_width=True):
            st.session_state.menu_atual = "controle_ponto"

        st.sidebar.markdown("### 📝 Documentos")
        if st.sidebar.button("� Memorandos/Ofícios", use_container_width=True):
            st.session_state.menu_atual = "memorandos_oficios"
        if st.sidebar.button("� Atas de Reunião", use_container_width=True):
            st.session_state.menu_atual = "atas_reuniao"

        st.sidebar.markdown("### � Gestão Financeira")
        if st.sidebar.button("💰 Notas Fiscais", use_container_width=True):
            st.session_state.menu_atual = "notas_fiscais"

        st.sidebar.markdown("### 🏢 Patrimônio")
        if st.sidebar.button("🏢 Controle Patrimônio", use_container_width=True):
            st.session_state.menu_atual = "controle_patrimonio"

        st.sidebar.markdown("### 📦 Estoque")
        if st.sidebar.button("� Materiais/Estoque", use_container_width=True):
            st.session_state.menu_atual = "controle_estoque"

        st.sidebar.markdown("### 📊 Relatórios")
        if st.sidebar.button("📊 Dashboard Diretoria", use_container_width=True):
            st.session_state.menu_atual = "dashboard_diretoria"

        # Área principal - mostrar conteúdo baseado na seleção
        if 'menu_atual' not in st.session_state:
            st.session_state.menu_atual = "dashboard_diretoria"

        # Mapeamento de funções
        menu_functions = {
            "controle_ponto": self.sistema_diretoria.controle_ponto_completo,
            "memorandos_oficios": self.gerenciar_memorandos_oficios,
            "atas_reuniao": self.sistema_diretoria.gerenciar_atas,
            "notas_fiscais": self.sistema_diretoria.controle_notas_fiscais,
            "controle_patrimonio": self.sistema_diretoria.controle_patrimonio,
            "controle_estoque": self.sistema_diretoria.controle_materiais_estoque,
            "dashboard_diretoria": self.dashboard_diretoria
        }

        # Executar função correspondente
        if st.session_state.menu_atual in menu_functions:
            menu_functions[st.session_state.menu_atual]()
        else:
            self.dashboard_diretoria()

    def menu_professor(self):
        """Menu do professor - agora integrado com SistemaProfessor"""
    # ...existing code...
        st.sidebar.title("👨‍🏫 Menu Professor")

        # Menu organizado por módulos
        st.sidebar.markdown("### 📊 Controle de Presença")
        if st.sidebar.button("📊 Controle de Presença", use_container_width=True):
            st.session_state.menu_professor = "controle_presenca"

        st.sidebar.markdown("### 📝 Lançamento de Notas")
        if st.sidebar.button("� Lançamento de Notas", use_container_width=True):
            st.session_state.menu_professor = "lancamento_notas"

        st.sidebar.markdown("### 📚 Planejamento de Aulas")
        if st.sidebar.button("� Planejamento de Aulas", use_container_width=True):
            st.session_state.menu_professor = "planejamento_aulas"

        st.sidebar.markdown("### 📊 Relatórios")
        if st.sidebar.button("📊 Relatórios e Estatísticas", use_container_width=True):
            st.session_state.menu_professor = "relatorios_professor"

        # Área principal - mostrar conteúdo baseado na seleção
        if 'menu_professor' not in st.session_state:
            st.session_state.menu_professor = "dashboard_professor"

        # Mapeamento de funções
        menu_functions = {
            "controle_presenca": self.sistema_professor.controle_presenca_completo,
            "lancamento_notas": self.sistema_professor.lancamento_notas_completo,
            "planejamento_aulas": self.sistema_professor.planejamento_aulas_completo,
            "relatorios_professor": self.sistema_professor.relatorios_professor_completo,
            "dashboard_professor": self.dashboard_professor
        }

        # Executar função correspondente
        if st.session_state.menu_professor in menu_functions:
            menu_functions[st.session_state.menu_professor]()
        else:
            self.dashboard_professor()

    def dashboard_professor(self):
        """Dashboard do professor"""
        st.header("📊 Dashboard Professor")
        
        # Métricas principais
        col1, col2, col3, col4 = st.columns(4)
        
        with col1:
            total_turmas = len(self.sistema_professor.turmas_info)
            st.metric("Turmas Ativas", total_turmas)
        
        with col2:
            total_alunos = sum(turma.total_alunos for turma in self.sistema_professor.turmas_info.values())
            st.metric("Total de Alunos", total_alunos)
        
        with col3:
            presencas_hoje = len([r for r in self.sistema_professor.registros_presenca 
                                if r.data == datetime.datetime.now().strftime("%Y-%m-%d")])
            st.metric("Presenças Hoje", presencas_hoje)
        
        with col4:
            notas_lancadas = len(self.sistema_professor.notas_alunos)
            st.metric("Notas Lançadas", notas_lancadas)
        
        # Seções do dashboard
        st.markdown("---")
        
        col1, col2 = st.columns(2)
        
        with col1:
            st.subheader("📚 Minhas Turmas")
            for codigo, turma in self.sistema_professor.turmas_info.items():
                st.write(f"**{turma.nome}** - {turma.total_alunos} alunos")
            
            st.subheader("📝 Atividades Recentes")
            # Mostrar últimas atividades
            if self.sistema_professor.planos_aula:
                ultimos_planos = sorted(self.sistema_professor.planos_aula, 
                                      key=lambda x: x.data_planejada, reverse=True)[:3]
                for plano in ultimos_planos:
                    st.write(f"• {plano.tema} - {plano.turma} ({plano.data_planejada})")
            else:
                st.info("Nenhum plano de aula cadastrado ainda.")
        
        with col2:
            st.subheader("📊 Estatísticas Gerais")
            total_aulas = len(self.sistema_professor.conteudos_aula)
            total_compensacoes = len(self.sistema_professor.compensacoes_falta)
            
            st.metric("Aulas Registradas", total_aulas)
            st.metric("Compensações de Falta", total_compensacoes)
            
            # Frequência geral
            if self.sistema_professor.registros_presenca:
                total_presencas = len([r for r in self.sistema_professor.registros_presenca if r.presente])
                total_registros = len(self.sistema_professor.registros_presenca)
                freq_geral = (total_presencas / total_registros * 100) if total_registros > 0 else 0
                st.metric("Frequência Geral", f"{freq_geral:.1f}%")
            
            st.subheader("⚠️ Alertas Importantes")
            
            alertas = []
            
            # Alunos com baixa frequência
            alunos_freq = {}
            for r in self.sistema_professor.registros_presenca:
                if r.rm_aluno not in alunos_freq:
                    alunos_freq[r.rm_aluno] = {'total': 0, 'presente': 0}
                alunos_freq[r.rm_aluno]['total'] += 1
                if r.presente:
                    alunos_freq[r.rm_aluno]['presente'] += 1
            
            alunos_baixa_freq = sum(1 for dados in alunos_freq.values() 
                                  if dados['total'] > 0 and (dados['presente'] / dados['total']) < 0.75)
            
            if alunos_baixa_freq > 0:
                alertas.append(f"⚠️ {alunos_baixa_freq} alunos com frequência < 75%")
            
            # Compensações pendentes
            compensacoes_pendentes = len([c for c in self.sistema_professor.compensacoes_falta 
                                        if c.status == "Pendente"])
            if compensacoes_pendentes > 0:
                alertas.append(f"📋 {compensacoes_pendentes} compensações pendentes")
            
            if alertas:
                for alerta in alertas:
                    st.warning(alerta)
            else:
                st.success("✅ Nenhum alerta crítico no momento")

    def dashboard_aluno(self):
        """Dashboard do aluno"""
        st.header("📊 Dashboard Aluno")
        
        # Verificar se há aluno logado
        if not self.sistema_aluno.aluno_logado:
            st.error("❌ Você precisa estar logado para acessar o dashboard.")
            return
        
        aluno = self.sistema_aluno.aluno_logado
        
        # Métricas principais
        col1, col2, col3, col4 = st.columns(4)
        
        with col1:
            st.metric("RM", aluno.rm)
        
        with col2:
            st.metric("Nome", aluno.username.split('@')[0].title())
        
        with col3:
            st.metric("Turma", getattr(aluno, 'turma', 'N/A'))
        
        with col4:
            # Calcular frequência atual (simulação)
            freq_atual = 85.5  # Em produção, calcular baseado nos dados reais
            st.metric("Frequência Atual", f"{freq_atual}%")
        
        # Seções do dashboard
        st.markdown("---")
        
        col1, col2 = st.columns(2)
        
        with col1:
            st.subheader("📊 Boletim Escolar")
            # Mostrar últimas notas (simulação)
            boletim_data = {
                'Disciplina': ['Matemática', 'Português', 'História', 'Ciências'],
                'Nota': [8.5, 7.2, 9.0, 6.8],
                'Situação': ['Aprovado', 'Aprovado', 'Aprovado', 'Recuperação']
            }
            df_boletim = pd.DataFrame(boletim_data)
            st.dataframe(df_boletim, use_container_width=True)
            
            # Média geral
            media_geral = sum(boletim_data['Nota']) / len(boletim_data['Nota'])
            st.metric("Média Geral", f"{media_geral:.1f}")
        
        with col2:
            st.subheader("📅 Frequência")
            # Mostrar frequência por disciplina (simulação)
            freq_data = {
                'Disciplina': ['Matemática', 'Português', 'História', 'Ciências'],
                'Presenças': [18, 16, 19, 15],
                'Total Aulas': [20, 20, 20, 20],
                'Percentual': ['90%', '80%', '95%', '75%']
            }
            df_freq = pd.DataFrame(freq_data)
            st.dataframe(df_freq, use_container_width=True)
            
            st.subheader("💬 Comunicados")
            # Mostrar comunicados não lidos (simulação)
            comunicados_nao_lidos = 3
            st.metric("Comunicados Não Lidos", comunicados_nao_lidos)
            
            if comunicados_nao_lidos > 0:
                st.info("Você tem comunicados importantes para ler!")
        
        # Próximas atividades
        st.markdown("---")
        st.subheader("📋 Próximas Atividades")
        
        atividades = [
            {"disciplina": "Matemática", "tipo": "Prova", "data": "2024-01-15", "descricao": "Prova de Geometria"},
            {"disciplina": "Português", "tipo": "Trabalho", "data": "2024-01-18", "descricao": "Redação sobre Literatura Brasileira"},
            {"disciplina": "Ciências", "tipo": "Atividade", "data": "2024-01-20", "descricao": "Experimento de Física"}
        ]
        
        for atividade in atividades:
            with st.expander(f"📚 {atividade['disciplina']} - {atividade['tipo']} ({atividade['data']})"):
                st.write(f"**Descrição:** {atividade['descricao']}")
                if st.button(f"Marcar como concluída - {atividade['disciplina']}", key=f"concluir_{atividade['disciplina']}"):
                    st.success("✅ Atividade marcada como concluída!")
        
        # Alertas importantes
        st.markdown("---")
        st.subheader("🚨 Alertas Importantes")
        
        alertas = []
        
        # Verificar frequência baixa
        if freq_atual < 75:
            alertas.append(f"⚠️ Sua frequência atual está baixa: {freq_atual}%")
        
        # Verificar notas em recuperação
        recuperacao = [d for d in boletim_data['Situação'] if d == 'Recuperação']
        if recuperacao:
            alertas.append(f"📝 Você está em recuperação em {len(recuperacao)} disciplina(s)")
        
        # Comunicados não lidos
        if comunicados_nao_lidos > 0:
            alertas.append(f"💬 Você tem {comunicados_nao_lidos} comunicado(s) não lido(s)")
        
        if alertas:
            for alerta in alertas:
                st.warning(alerta)
        else:
            st.success("✅ Nenhum alerta crítico no momento")

    def menu_aluno(self):
        """Menu do aluno - agora integrado com SistemaAluno"""
    # ...existing code...
        # Verificar se há aluno logado no sistema_aluno
        if not self.sistema_aluno.aluno_logado:
            # Tentar fazer login automático se houver usuário logado no sistema
            if self.usuario_logado and self.usuario_logado.tipo == 'ALUNO':
                # Usar o RM como username e senha padrão
                rm = self.usuario_logado.username
                senha_padrao = f"{rm}123"
                if self.sistema_aluno.fazer_login_aluno(rm, senha_padrao):
                    st.success(f"✅ Bem-vindo, {self.sistema_aluno.aluno_logado.email.split('@')[0].title()}!")
                else:
                    st.error("❌ Falha no login do aluno. Entre em contato com a secretaria.")
                    return

        # Se conseguiu logar, mostrar menu do aluno
        if self.sistema_aluno.aluno_logado:
            self.sistema_aluno.menu_aluno_completo()
        else:
            st.error("❌ Acesso negado. Você não tem permissão para acessar o portal do aluno.")

    def menu_funcionario(self):
        """Menu do funcionário - agora integrado com SistemaFuncionario"""
    # ...existing code...
        self.sistema_funcionario.menu_funcionario_completo()

    def dashboard_funcionario(self):
        """Dashboard do funcionário"""
        st.header("📊 Dashboard Funcionário")
        
        # Métricas principais
        col1, col2, col3, col4 = st.columns(4)
        
        with col1:
            materiais_uso = len(self.sistema_funcionario.usos_materiais)
            st.metric("Materiais em Uso", materiais_uso)
        
        with col2:
            solicitacoes_pendentes = len([s for s in self.sistema_funcionario.solicitacoes_materiais if s.status == "Pendente"])
            st.metric("Solicitações Pendentes", solicitacoes_pendentes)
        
        with col3:
            transportes_ativos = len([t for t in self.sistema_funcionario.transportes_alunos if t.ativo])
            st.metric("Transportes Ativos", transportes_ativos)
        
        with col4:
            chamadas_hoje = len([c for c in self.sistema_funcionario.chamadas_series 
                               if c.data == datetime.datetime.now().strftime("%Y-%m-%d")])
            st.metric("Chamadas Hoje", chamadas_hoje)
        
        # Seções do dashboard
        st.markdown("---")
        
        col1, col2 = st.columns(2)
        
        with col1:
            st.subheader("📦 Controle de Materiais")
            # Mostrar materiais em uso (simulação)
            materiais_data = {
                'Material': ['Lápis', 'Borracha', 'Caderno', 'Caneta'],
                'Quantidade': [5, 2, 3, 4],
                'Entregue Para': ['João', 'Maria', 'Pedro', 'Ana']
            }
            df_materiais = pd.DataFrame(materiais_data)
            st.dataframe(df_materiais, use_container_width=True)
            
            st.subheader("🚐 Transportes Ativos")
            # Mostrar transportes ativos (simulação)
            transportes_data = {
                'Rota': ['Centro → Escola', 'Bairro → Escola', 'Escola → Centro'],
                'Alunos': [15, 12, 18],
                'Horário': ['07:00', '07:15', '12:00']
            }
            df_transportes = pd.DataFrame(transportes_data)
            st.dataframe(df_transportes, use_container_width=True)
        
        with col2:
            st.subheader("📋 Chamadas Recentes")
            # Mostrar chamadas recentes (simulação)
            chamadas_data = {
                'Turma': ['5A', '6B', '7A', '8C'],
                'Presentes': [25, 22, 28, 20],
                'Ausentes': [2, 3, 1, 4],
                'Justificadas': [1, 0, 2, 1]
            }
            df_chamadas = pd.DataFrame(chamadas_data)
            st.dataframe(df_chamadas, use_container_width=True)
            
            st.subheader("📊 Consumo de Materiais")
            # Mostrar consumo mensal (simulação)
            consumo_data = {
                'Material': ['Papel A4', 'Detergente', 'Caneta Azul'],
                'Consumido (mês)': [50, 20, 30],
                'Unidade': ['Pacotes', 'Litros', 'Caixas']
            }
            df_consumo = pd.DataFrame(consumo_data)
            st.dataframe(df_consumo, use_container_width=True)
        
        # Alertas importantes
        st.markdown("---")
        st.subheader("🚨 Alertas Importantes")
        
        alertas = []
        
        # Solicitações pendentes
        if solicitacoes_pendentes > 0:
            alertas.append(f"📋 Você tem {solicitacoes_pendentes} solicitação(ões) de material pendente(s)")
        
        # Materiais em uso sem devolução
        materiais_atraso = 3  # Simulação
        if materiais_atraso > 0:
            alertas.append(f"⚠️ {materiais_atraso} material(is) em uso há mais de 7 dias")
        
        # Transportes com problemas
        transportes_problema = 1  # Simulação
        if transportes_problema > 0:
            alertas.append(f"🚨 {transportes_problema} transporte(s) com problema(s) reportado(s)")
        
        if alertas:
            for alerta in alertas:
                st.warning(alerta)
        else:
            st.success("✅ Nenhum alerta crítico no momento")

    # ==================== FUNCIONALIDADES ====================

    def gerenciar_usuarios(self):
        """Gerenciamento de usuários"""
        st.markdown("""
        <style>
        .botao-container {
            display: flex;
            gap: 12px;
            margin: 16px 0;
            flex-wrap: wrap;
            justify-content: center;
        }
        .btn-info {
            background-color: #E3F2FD;
            border: 1px solid #90CAF9;
            border-radius: 8px;
            padding: 12px 16px;
            cursor: pointer;
            display: flex;
            align-items: center;
            gap: 8px;
            font-weight: 600;
            color: #1565C0;
            transition: all 0.3s ease;
            font-size: 16px;
            margin-bottom: 8px;
        }
        .btn-success {
            background-color: #E8F5E9;
            border: 1px solid #81C784;
            color: #2E7D32;
        }
        .btn-warning {
            background-color: #FFF3E0;
            border: 1px solid #FFB74D;
            color: #E65100;
        }
        .btn-error {
            background-color: #FFEBEE;
            border: 1px solid #EF5350;
            color: #C62828;
        }
        .btn-info:hover, .btn-success:hover, .btn-warning:hover, .btn-error:hover {
            transform: translateY(-2px);
            box-shadow: 0 4px 12px rgba(0,0,0,0.15);
        }
        </style>
        """, unsafe_allow_html=True)

        st.markdown("<h1 style='text-align: center; margin-bottom: 32px;'>👥 Gerenciamento de Usuários - Super Usuário</h1>", unsafe_allow_html=True)
        menu_items = [
            ("➕ Novo Usuário", "novo_usuario", "btn-info"),
            ("📋 Listar Usuários", "listar_usuarios", "btn-success"),
            ("🔍 Buscar Usuário", "buscar_usuario", "btn-warning"),
            ("⚙️ Configurações", "configuracoes_sistema", "btn-info"),
            ("📊 Dashboard", "dashboard_super", "btn-success"),
            ("📝 Logs Sistema", "logs_sistema", "btn-warning"),
            ("📊 Relatórios", "relatorios", "btn-info"),
            ("🔗 Integrações", "integracoes", "btn-success"),
            ("⛏️ Mineração", "mineracao", "btn-warning"),
            ("BACK Voltar", "voltar", "btn-error")
        ]
        st.markdown("<div class='botao-container'>", unsafe_allow_html=True)
        for label, value, css_class in menu_items:
            st.markdown(f"<button class='{css_class}' disabled>{label}</button>", unsafe_allow_html=True)
        st.markdown("</div>", unsafe_allow_html=True)
        # Botões funcionais reais (invisíveis, mas acionam ação)
        cols = st.columns(5)
        for i, (label, value, css_class) in enumerate(menu_items):
            with cols[i % 5]:
                if st.button(label, key=f"menu_{value}"):
                    st.session_state.super_menu = value

    def adicionar_usuario(self):
        """Adicionar novo usuário"""
        st.subheader("Adicionar Novo Usuário")

        with st.form("add_user_form"):
            username = st.text_input("Username")
            password = st.text_input("Senha", type="password")
            tipo = st.selectbox("Tipo", ["ALUNO", "PROFESSOR", "SECRETARIA", "DIRETORIA", "FUNCIONARIO", "SUPER_USUARIO"])
            nome_completo = st.text_input("Nome Completo")
            email = st.text_input("Email")
            telefone = st.text_input("Telefone")
            cpf = st.text_input("CPF")

            submitted = st.form_submit_button("Adicionar Usuário")

            if submitted:
                if username and password and nome_completo:
                    # Verificar se usuário já existe
                    if self.db.collection('usuarios').document(username).get().exists:
                        st.error("Usuário já existe!")
                    else:
                        usuario = Usuario(username, password, tipo, nome_completo, email, telefone, cpf)
                        self.db.collection('usuarios').document(username).set(usuario.to_dict())
                        st.success("Usuário adicionado com sucesso!")
                else:
                    st.error("Preencha todos os campos obrigatórios!")

    def editar_usuario(self):
        """Editar usuário existente"""
        st.subheader("Editar Usuário")

        usuarios = self.get_usuarios()
        usernames = list(usuarios.keys())

        if usernames:
            selected_user = st.selectbox("Selecione o usuário", usernames)

            if selected_user:
                usuario = usuarios[selected_user]

                with st.form("edit_user_form"):
                    novo_username = st.text_input("Username", value=usuario.username)
                    novo_tipo = st.selectbox("Tipo", ["ALUNO", "PROFESSOR", "SECRETARIA", "DIRETORIA", "FUNCIONARIO", "SUPER_USUARIO"], index=["ALUNO", "PROFESSOR", "SECRETARIA", "DIRETORIA", "FUNCIONARIO", "SUPER_USUARIO"].index(usuario.tipo))
                    novo_nome = st.text_input("Nome Completo", value=usuario.nome_completo)
                    novo_email = st.text_input("Email", value=usuario.email)
                    novo_telefone = st.text_input("Telefone", value=usuario.telefone)
                    novo_cpf = st.text_input("CPF", value=usuario.cpf)
                    ativo = st.checkbox("Ativo", value=usuario.ativo)

                    submitted = st.form_submit_button("Salvar Alterações")

                    if submitted:
                        updates = {
                            'tipo': novo_tipo,
                            'nome_completo': novo_nome,
                            'email': novo_email,
                            'telefone': novo_telefone,
                            'cpf': novo_cpf,
                            'ativo': ativo
                        }

                        if novo_username != usuario.username:
                            # Se mudou o username, criar novo documento e deletar o antigo
                            self.db.collection('usuarios').document(novo_username).set({
                                **usuario.to_dict(),
                                **updates,
                                'username': novo_username
                            })
                            self.db.collection('usuarios').document(usuario.username).delete()
                        else:
                            self.db.collection('usuarios').document(usuario.username).update(updates)

                        st.success("Usuário atualizado com sucesso!")
                        st.rerun()
        else:
            st.info("Nenhum usuário encontrado.")

    def remover_usuario(self):
        """Remover usuário"""
        st.subheader("Remover Usuário")

        usuarios = self.get_usuarios()
        usernames = [u for u in usuarios.keys() if u != 'admin']  # Não permitir remover admin

        if usernames:
            selected_user = st.selectbox("Selecione o usuário para remover", usernames)

            if selected_user and st.button("Confirmar Remoção", type="primary"):
                self.db.collection('usuarios').document(selected_user).delete()
                st.success("Usuário removido com sucesso!")
                st.rerun()
        else:
            st.info("Nenhum usuário disponível para remoção.")

    def listar_usuarios(self):
        """Listar todos os usuários"""
        st.subheader("Lista de Usuários")

        usuarios = self.get_usuarios()

        if usuarios:
            # Converter para DataFrame para melhor visualização
            data = []
            for username, user in usuarios.items():
                data.append({
                    'Username': username,
                    'Nome': user.nome_completo,
                    'Tipo': user.tipo,
                    'Email': user.email,
                    'Status': 'Ativo' if user.ativo else 'Inativo',
                    'Último Acesso': user.ultimo_acesso or 'Nunca'
                })

            df = pd.DataFrame(data)
            st.dataframe(df, use_container_width=True)
        else:
            st.info("Nenhum usuário encontrado.")

    def dashboard_administrativo(self):
        """Dashboard administrativo"""
        st.header("📈 Dashboard Administrativo")

        usuarios = self.get_usuarios()

        # Estatísticas gerais
        col1, col2, col3, col4 = st.columns(4)

        with col1:
            st.metric("Total de Usuários", len(usuarios))

        with col2:
            ativos = sum(1 for u in usuarios.values() if u.ativo)
            st.metric("Usuários Ativos", ativos)

        with col3:
            inativos = sum(1 for u in usuarios.values() if not u.ativo)
            st.metric("Usuários Inativos", inativos)

        with col4:
            tipos_unicos = len(set(u.tipo for u in usuarios.values()))
            st.metric("Tipos de Usuário", tipos_unicos)

        # Gráfico de usuários por tipo
        st.subheader("👥 Usuários por Tipo")
        tipos_count = {}
        for user in usuarios.values():
            tipos_count[user.tipo] = tipos_count.get(user.tipo, 0) + 1

        if tipos_count:
            tipos_df = pd.DataFrame(list(tipos_count.items()), columns=['Tipo', 'Quantidade'])
            st.bar_chart(tipos_df.set_index('Tipo'))

        # Lista de usuários recentes
        st.subheader("🕐 Usuários com Acesso Recente")
        usuarios_recentes = sorted(
            [(u.username, u.ultimo_acesso) for u in usuarios.values() if u.ultimo_acesso],
            key=lambda x: x[1],
            reverse=True
        )[:10]

        if usuarios_recentes:
            recentes_df = pd.DataFrame(usuarios_recentes, columns=['Username', 'Último Acesso'])
            st.dataframe(recentes_df, use_container_width=True)
        else:
            st.info("Nenhum acesso recente encontrado.")

    # ==================== FUNCIONALIDADES PLACEHOLDER ====================

    def gerenciar_historico_escolar(self):
        st.header("📊 Histórico Escolar")
        st.info("🚧 Funcionalidade em desenvolvimento...")

    def controle_professores_funcionarios(self):
        st.header("👨‍🏫 Controle de Professores e Funcionários")
        st.info("🚧 Funcionalidade em desenvolvimento...")

    def gerenciar_acumulo_cargo(self):
        st.header("📑 Gerenciamento de Acúmulo de Cargo")
        st.info("🚧 Funcionalidade em desenvolvimento...")

    def gerenciar_atestados(self):
        st.header("🏥 Gerenciamento de Atestados")
        st.info("🚧 Funcionalidade em desenvolvimento...")

    def ficha_cem_professores(self):
        st.header("📋 Ficha CEM - Professores")
        st.info("🚧 Funcionalidade em desenvolvimento...")

    def gerar_convocacao(self):
        st.header("📨 Gerar Convocações")
        st.info("🚧 Funcionalidade em desenvolvimento...")

    def gerenciar_decretos_comunicados(self):
        st.header("📰 Decretos e Comunicados")
        st.info("🚧 Funcionalidade em desenvolvimento...")

    def gerenciar_bilhetes(self):
        st.header("📝 Gerenciamento de Bilhetes")
        st.info("🚧 Funcionalidade em desenvolvimento...")

    def gerar_memorando(self):
        st.header("📄 Gerar Memorandos")
        st.info("🚧 Funcionalidade em desenvolvimento...")

    def gerar_oficio(self):
        st.header("📮 Gerar Ofícios")
        st.info("🚧 Funcionalidade em desenvolvimento...")

    def gerar_lista_presenca(self):
        st.header("✅ Gerar Listas de Presença")
        st.info("🚧 Funcionalidade em desenvolvimento...")

    def gerar_lista_assinatura(self):
        st.header("✍️ Gerar Listas para Assinaturas")
        st.info("🚧 Funcionalidade em desenvolvimento...")

    def criar_lista_personalizada(self):
        st.header("📝 Criar Listas Personalizadas")
        st.info("🚧 Funcionalidade em desenvolvimento...")

    def gerenciar_transporte(self):
        st.header("🚌 Gerenciamento de Transporte Escolar")
        st.info("🚧 Funcionalidade em desenvolvimento...")

    def emprestar_livro(self):
        st.subheader("Emprestar Livro")
        st.info("🚧 Funcionalidade em desenvolvimento...")

    def devolver_livro(self):
        st.subheader("Devolver Livro")
        st.info("🚧 Funcionalidade em desenvolvimento...")

    def livros_emprestados(self):
        st.subheader("Livros Emprestados")
        st.info("🚧 Funcionalidade em desenvolvimento...")

    def relatorio_biblioteca(self):
        st.subheader("Relatório da Biblioteca")
        st.info("🚧 Funcionalidade em desenvolvimento...")

    def editar_aluno(self):
        st.subheader("Editar Dados do Aluno")
        st.info("🚧 Funcionalidade em desenvolvimento...")

    def transferir_aluno(self):
        st.subheader("Transferir Aluno")
        st.info("🚧 Funcionalidade em desenvolvimento...")

    def cancelar_matricula(self):
        st.subheader("Cancelar Matrícula")
        st.info("🚧 Funcionalidade em desenvolvimento...")

    def consultar_prontuario(self):
        st.subheader("Consultar Prontuário")
        st.info("🚧 Funcionalidade em desenvolvimento...")

    def listar_prontuarios_aluno(self):
        st.subheader("Prontuários por Aluno")
        st.info("🚧 Funcionalidade em desenvolvimento...")

    def prontuarios_confidenciais(self):
        st.subheader("Prontuários Confidenciais")
        st.info("🚧 Funcionalidade em desenvolvimento...")

    def criar_prontuario(self):
        st.subheader("Criar Novo Prontuário")
        st.info("🚧 Funcionalidade em desenvolvimento...")

    def editar_prontuario(self):
        st.subheader("Editar Prontuário")
        st.info("🚧 Funcionalidade em desenvolvimento...")

    def relatorio_prontuarios(self):
        st.subheader("Relatório de Prontuários")
        st.info("🚧 Funcionalidade em desenvolvimento...")

    def consultar_frequencia(self):
        st.subheader("Consultar Frequência")
        st.info("🚧 Funcionalidade em desenvolvimento...")

    def relatorio_frequencia(self):
        st.subheader("Relatório de Frequência")
        st.info("🚧 Funcionalidade em desenvolvimento...")

    def adicionar_livro(self):
        st.subheader("Adicionar Livro")
        st.info("🚧 Funcionalidade em desenvolvimento...")

    def consultar_livro(self):
        st.subheader("Consultar Livro")
        st.info("🚧 Funcionalidade em desenvolvimento...")

    # Manter as funções antigas para compatibilidade
        st.subheader("Relatório por Turma")
        st.info("🚧 Funcionalidade em desenvolvimento...")

    def alunos_baixa_frequencia(self):
        st.subheader("Alunos com Baixa Frequência")
        st.info("🚧 Funcionalidade em desenvolvimento...")

    def justificar_faltas(self):
        st.subheader("Justificar Faltas")
        st.info("🚧 Funcionalidade em desenvolvimento...")

    # Manter as funções antigas para compatibilidade
    def gerenciar_alunos(self):
        st.header("🎓 Gerenciamento de Alunos")
        st.info("🚧 Funcionalidade em desenvolvimento...")

    def gerenciar_professores(self):
        st.header("👨‍🏫 Gerenciamento de Professores")
        st.info("🚧 Funcionalidade em desenvolvimento...")

    def gerenciar_turmas(self):
        st.header("📚 Gerenciamento de Turmas")
        st.info("🚧 Funcionalidade em desenvolvimento...")

    def gerar_relatorios(self):
        st.header("📊 Relatórios Gerais")
        st.info("🚧 Funcionalidade em desenvolvimento...")

    def configuracoes_sistema(self):
        st.header("⚙️ Configurações do Sistema")
        st.info("🚧 Funcionalidade em desenvolvimento...")

    def backup_sistema(self):
        st.header("🗄️ Backup do Sistema")
        st.info("🚧 Funcionalidade em desenvolvimento...")

    def gerenciar_prontuarios(self):
        """Gerenciamento de prontuários médicos"""
        st.header("� Gerenciamento de Prontuários")

        tab1, tab2, tab3, tab4, tab5 = st.tabs([
            "➕ Novo Prontuário", "🔍 Consultar", "✏️ Editar", "📋 Listar", "📊 Relatórios"
        ])

        with tab1:
            self.criar_prontuario()
        with tab2:
            self.consultar_prontuario()
        with tab3:
            self.editar_prontuario()
        with tab4:
            self.listar_prontuarios_aluno()
        with tab5:
            self.relatorio_prontuarios()

    def gerar_declaracao(self):
        """Geração de declarações"""
        st.header("📄 Gerar Declarações")
        st.info("🚧 Funcionalidade em desenvolvimento...")

    def gerenciar_frequencia(self):
        """Gerenciamento de frequência"""
        st.header("📅 Gerenciamento de Frequência")

        tab1, tab2, tab3, tab4 = st.tabs([
            "📝 Lançar Frequência", "📊 Consultar", "📋 Relatórios", "⚖️ Justificar Faltas"
        ])

        with tab1:
            self.lancar_frequencia()
        with tab2:
            self.consultar_frequencia()
        with tab3:
            self.relatorio_frequencia()
        with tab4:
            self.justificar_faltas()

    def controle_livros(self):
        """Controle de biblioteca"""
        st.header("📚 Controle de Biblioteca")

        tab1, tab2, tab3, tab4, tab5 = st.tabs([
            "➕ Adicionar Livro", "🔍 Consultar", "📖 Emprestar", "↩️ Devolver", "📊 Relatórios"
        ])

        with tab1:
            self.adicionar_livro()
        with tab2:
            self.consultar_livro()
        with tab3:
            self.emprestar_livro()
        with tab4:
            self.devolver_livro()
        with tab5:
            self.relatorio_biblioteca()
    def matricular_aluno(self):
        st.header("📝 Matricular Aluno")
        st.info("🚧 Funcionalidade em desenvolvimento...")

    def emitir_documentos(self):
        st.header("📄 Emitir Documentos")
        st.info("🚧 Funcionalidade em desenvolvimento...")

    def gerenciar_calendario(self):
        st.header("📅 Gerenciar Calendário")
        st.info("🚧 Funcionalidade em desenvolvimento...")

    def atendimento_pais(self):
        st.header("📞 Atendimento aos Pais")
        st.info("🚧 Funcionalidade em desenvolvimento...")

    def relatorios_matriculas(self):
        st.header("📊 Relatórios de Matrículas")
        st.info("🚧 Funcionalidade em desenvolvimento...")

    # Funcionalidades da Diretoria
    def dashboard_diretoria(self):
        """Dashboard administrativo da diretoria"""
        st.header("📊 Dashboard Diretoria")
        
        # Métricas principais
        col1, col2, col3, col4 = st.columns(4)
        
        with col1:
            total_prof_func = len(self.sistema_diretoria.professores) + len(self.sistema_diretoria.funcionarios)
            st.metric("Professores + Funcionários", total_prof_func)
        
        with col2:
            total_ponto_hoje = len([r for r in self.sistema_diretoria.registros_ponto if r.data == datetime.datetime.now().strftime("%Y-%m-%d")])
            st.metric("Registros de Ponto Hoje", total_ponto_hoje)
        
        with col3:
            total_patrimonio = len(self.sistema_diretoria.patrimonios)
            st.metric("Itens de Patrimônio", total_patrimonio)
        
        with col4:
            total_estoque = len(self.sistema_diretoria.estoque)
            st.metric("Itens em Estoque", total_estoque)
        
        # Seções do dashboard
        st.markdown("---")
        
        col1, col2 = st.columns(2)
        
        with col1:
            st.subheader("� Financeiro")
            total_nfs = len(self.sistema_diretoria.notas_fiscais)
            valor_total_nfs = sum(nf.valor_total for nf in self.sistema_diretoria.notas_fiscais)
            st.metric("Notas Fiscais", total_nfs)
            st.metric("Valor Total NFs", f"R$ {valor_total_nfs:,.2f}")
            
            st.subheader("📋 Documentos")
            total_atas = len(self.sistema_diretoria.atas)
            st.metric("Atas Criadas", total_atas)
        
        with col2:
            st.subheader("🏢 Patrimônio")
            valor_total_patrimonio = sum(pat.valor_aquisicao for pat in self.sistema_diretoria.patrimonios.values() if pat.em_uso)
            st.metric("Valor Total Ativo", f"R$ {valor_total_patrimonio:,.2f}")
            
            st.subheader("📦 Estoque")
            itens_baixo_estoque = sum(1 for item in self.sistema_diretoria.estoque.values() if item.quantidade_atual <= item.quantidade_minima)
            valor_total_estoque = sum(item.quantidade_atual * item.valor_unitario for item in self.sistema_diretoria.estoque.values())
            st.metric("Itens Baixo Estoque", itens_baixo_estoque)
            st.metric("Valor Total Estoque", f"R$ {valor_total_estoque:,.2f}")
        
        # Alertas importantes
        st.markdown("---")
        st.subheader("🚨 Alertas Importantes")
        
        alertas = []
        
        # Itens em falta no estoque
        itens_falta = [item for item in self.sistema_diretoria.estoque.values() if item.quantidade_atual == 0]
        if itens_falta:
            alertas.append(f"❌ {len(itens_falta)} itens em falta no estoque")
        
        # Itens baixo estoque
        itens_baixo = [item for item in self.sistema_diretoria.estoque.values() if 0 < item.quantidade_atual <= item.quantidade_minima]
        if itens_baixo:
            alertas.append(f"⚠️ {len(itens_baixo)} itens com baixo estoque")
        
        # NFs pendentes
        nfs_pendentes = [nf for nf in self.sistema_diretoria.notas_fiscais if nf.status_pagamento == "Pendente"]
        if nfs_pendentes:
            alertas.append(f"💰 {len(nfs_pendentes)} notas fiscais pendentes de pagamento")
        
        if alertas:
            for alerta in alertas:
                st.warning(alerta)
        else:
            st.success("✅ Nenhum alerta crítico no momento")

    def gestao_professores(self):
        st.header("👨‍🏫 Gestão de Professores")
        st.info("🚧 Funcionalidade em desenvolvimento...")

    def indicadores_desempenho(self):
        st.header("📈 Indicadores de Desempenho")
        st.info("🚧 Funcionalidade em desenvolvimento...")

    def gestao_financeira(self):
        st.header("💰 Gestão Financeira")
        st.info("🚧 Funcionalidade em desenvolvimento...")

    def aprovar_solicitacoes(self):
        st.header("📋 Aprovar Solicitações")
        st.info("🚧 Funcionalidade em desenvolvimento...")

    # Funcionalidades do Professor
    def minhas_turmas(self):
        st.header("📚 Minhas Turmas")
        st.info("🚧 Funcionalidade em desenvolvimento...")

    def lancar_notas(self):
        st.header("📝 Lançar Notas")
        st.info("🚧 Funcionalidade em desenvolvimento...")

    def lancar_frequencia(self):
        st.header("📅 Lançar Frequência")
        st.info("🚧 Funcionalidade em desenvolvimento...")

    def plano_aula(self):
        st.header("📖 Plano de Aula")
        st.info("🚧 Funcionalidade em desenvolvimento...")

    def comunicados_professor(self):
        st.header("💬 Comunicados")
        st.info("🚧 Funcionalidade em desenvolvimento...")

    # Funcionalidades do Aluno
    def visualizar_boletim(self):
        st.header("📊 Boletim")
        st.info("🚧 Funcionalidade em desenvolvimento...")

    def visualizar_frequencia(self):
        st.header("📅 Frequência")
        st.info("🚧 Funcionalidade em desenvolvimento...")

    def material_estudo(self):
        st.header("📚 Material de Estudo")
        st.info("🚧 Funcionalidade em desenvolvimento...")

    def mensagens_aluno(self):
        st.header("💬 Mensagens")
        st.info("🚧 Funcionalidade em desenvolvimento...")

    def calendario_escolar(self):
        st.header("📆 Calendário Escolar")
        st.info("🚧 Funcionalidade em desenvolvimento...")

    # Funcionalidades do Funcionário
    def registro_ponto(self):
        st.header("🕐 Registro de Ponto")
        st.info("🚧 Funcionalidade em desenvolvimento...")

    def tarefas_dia(self):
        st.header("📋 Tarefas do Dia")
        st.info("🚧 Funcionalidade em desenvolvimento...")

    def solicitacoes_manutencao(self):
        st.header("🔧 Solicitações de Manutenção")
        st.info("🚧 Funcionalidade em desenvolvimento...")

    def controle_estoque(self):
        st.header("📦 Controle de Estoque")
        st.info("🚧 Funcionalidade em desenvolvimento...")

    def gerenciar_memorandos_oficios(self):
        """Gerencia memorandos e ofícios"""
        st.header("📝 Memorandos e Ofícios")
        
        col1, col2, col3, col4 = st.columns(4)
        with col1:
            if st.button("📝 Criar Memorando", use_container_width=True):
                st.session_state.menu_diretoria = "criar_memorando"
        with col2:
            if st.button("📮 Criar Ofício", use_container_width=True):
                st.session_state.menu_diretoria = "criar_oficio"
        with col3:
            if st.button("📋 Listar Documentos", use_container_width=True):
                st.session_state.menu_diretoria = "listar_documentos"
        with col4:
            if st.button("� Voltar", use_container_width=True):
                return
        
        if 'menu_diretoria' not in st.session_state:
            st.session_state.menu_diretoria = None
        
        if st.session_state.menu_diretoria == "criar_memorando":
            self.criar_memorando()
        elif st.session_state.menu_diretoria == "criar_oficio":
            self.criar_oficio()
        elif st.session_state.menu_diretoria == "listar_documentos":
            self.listar_documentos()
    
    def criar_memorando(self):
        """Cria novo memorando"""
        st.subheader("Criar Memorando Interno")
        
        with st.form("memorando_form"):
            col1, col2 = st.columns(2)
            with col1:
                numero = f"MEMO-{datetime.datetime.now().strftime('%Y')}/{random.randint(1, 999):03d}"
                st.text_input("Número", value=numero, disabled=True)
                de_setor = st.text_input("De (Setor/Cargo)")
                para_setor = st.text_input("Para (Setor/Cargo)")
            
            with col2:
                data = datetime.datetime.now().strftime("%d de %B de %Y")
                st.text_input("Data", value=data, disabled=True)
                assunto = st.text_input("Assunto")
            
            conteudo = st.text_area("Conteúdo do memorando", height=200)
            
            submitted = st.form_submit_button("Gerar Memorando")
            
            if submitted and de_setor and para_setor and assunto and conteudo:
                documento = f"""
{'='*80}
                        ESCOLA ESTADUAL MODELO
                         MEMORANDO INTERNO
{'='*80}

Memorando nº: {numero}
Data: {data}

DE: {de_setor}
PARA: {para_setor}

ASSUNTO: {assunto}

{'-'*80}

{conteudo}

{'-'*80}

Atenciosamente,


_______________________________
{de_setor}
Escola Estadual Modelo

{'='*80}
"""
                
                st.success("✅ Memorando gerado com sucesso!")
                st.code(documento, language="text")
                
                # Opção para download
                st.download_button(
                    label="📥 Baixar Memorando",
                    data=documento,
                    file_name=f"memorando_{numero.replace('/', '_')}.txt",
                    mime="text/plain"
                )
    
    def criar_oficio(self):
        """Cria novo ofício"""
        st.subheader("Criar Ofício")
        
        st.markdown("""
            <style>
            body, .stApp {
                background: linear-gradient(135deg, #0f3460 0%, #16a085 50%, #e94b3c 100%) !important;
                background-size: 400% 400%;
                animation: gradient 15s ease infinite;
                min-height: 100vh;
            }
            @keyframes gradient {
                0% { background-position: 0% 50%; }
                50% { background-position: 100% 50%; }
                100% { background-position: 0% 50%; }
            }
            .login-box {
                background: rgba(60, 60, 60, 0.85);
                border-radius: 15px;
                padding: 40px 30px 30px 30px;
                max-width: 380px;
                margin: 60px auto;
                box-shadow: 0 20px 60px rgba(0, 0, 0, 0.5);
                backdrop-filter: blur(10px);
                border: 1px solid rgba(255, 255, 255, 0.1);
            }
            .avatar {
                width: 60px;
                height: 60px;
                background: linear-gradient(135deg, #6366f1, #4f46e5);
                border-radius: 50%;
                margin: -30px auto 20px auto;
                display: flex;
                align-items: center;
                justify-content: center;
                font-size: 30px;
                box-shadow: 0 5px 15px rgba(99, 102, 241, 0.4);
            }
            .login-title {
                text-align: center;
                color: #fff;
                margin-bottom: 30px;
                font-size: 24px;
                font-weight: 600;
                letter-spacing: 2px;
            }
            .form-label {
                color: #fff;
                font-size: 14px;
                font-weight: 500;
                margin-bottom: 8px;
            }
            .placeholder-text {
                color: #999;
                font-size: 12px;
                font-weight: 300;
                margin-bottom: 4px;
            }
            .footer-links {
                display: flex;
                justify-content: space-between;
                margin-top: 20px;
                font-size: 13px;
            }
            .footer-links a {
                color: #999;
                text-decoration: none;
                transition: color 0.3s ease;
            }
            .footer-links a:hover {
                color: #6366f1;
            }
            </style>
        """, unsafe_allow_html=True)

        st.markdown("""
        <div class="login-box">
            <div class="avatar">👤</div>
            <div class="login-title">LOG-IN</div>
        </div>
        """, unsafe_allow_html=True)

        # Centralizar o formulário usando colunas
        col1, col2, col3 = st.columns([1,2,1])
        with col2:
            with st.form("login_form"):
                st.markdown('<div class="form-label">Username</div>', unsafe_allow_html=True)
                st.markdown('<div class="placeholder-text">Who are you ?</div>', unsafe_allow_html=True)
                username = st.text_input("", key="username_login")
                st.markdown('<div class="form-label">Password</div>', unsafe_allow_html=True)
                st.markdown('<div class="placeholder-text">Prove that it is true</div>', unsafe_allow_html=True)
                password = st.text_input("", type="password", key="password_login")
                submitted = st.form_submit_button("Login")
                if submitted:
                    if username and password:
                        if sistema.fazer_login(username, password):
                            st.session_state.usuario_logado = sistema.usuario_logado
                            st.session_state.sessao_ativa = True
                            st.success("✅ Login realizado com sucesso!")
                            st.rerun()
                    else:
                        st.error("Preencha usuário e senha!")
            st.markdown('<div class="footer-links"><a href="#forgot">Lost your password?</a><a href="#signup">Don\'t have an account?</a></div>', unsafe_allow_html=True)
            referencia = st.text_input("Referência (opcional)")
            conteudo = st.text_area("Conteúdo do ofício", height=200)
            
            submitted = st.form_submit_button("Gerar Ofício")
            
            if submitted and nome_dest and cargo_dest and instituicao_dest and endereco_dest and cidade_dest and assunto and conteudo:
                data = datetime.datetime.now().strftime("%d de %B de %Y")
                
                documento = f"""
{'='*90}
                           ESCOLA ESTADUAL MODELO
                    Rua Principal, 123 - Centro - Cidade/UF
                       Tel: (00) 0000-0000 - CNPJ: 00.000.000/0001-00
{'='*90}

Ofício nº {numero}                                    {data}

A Sua Senhoria o(a) Senhor(a)
{nome_dest}
{cargo_dest}
{instituicao_dest}
{endereco_dest}
{cidade_dest}

Assunto: {assunto}
{"Ref.: " + referencia if referencia else ""}

Prezado(a) Senhor(a),

{conteudo}

        Sendo o que tínhamos para o momento, colocamo-nos à disposição para 
quaisquer esclarecimentos que se fizerem necessários.

        Atenciosamente,


                              _______________________________
                                      Diretor(a) Escolar
                                  Escola Estadual Modelo

{'='*90}
"""
                
                st.success("✅ Ofício gerado com sucesso!")
                st.code(documento, language="text")
                
                # Opção para download
                st.download_button(
                    label="📥 Baixar Ofício",
                    data=documento,
                    file_name=f"oficio_{numero.replace('/', '_')}.txt",
                    mime="text/plain"
                )
    
    def listar_documentos(self):
        """Lista documentos criados"""
        st.subheader("Documentos Criados")
        st.info("📝 Funcionalidade em desenvolvimento - documentos serão listados aqui quando criados.")

    def gerenciar_rm(self):
        """Gerenciamento de Registro de Matrícula (RM)"""
        st.header("📝 Gerenciamento de RM - Registro de Matrícula")

        tab1, tab2, tab3, tab4, tab5, tab6 = st.tabs([
            "➕ Novo RM", "🔍 Consultar", "✏️ Editar", "📋 Listar", "🔄 Transferir", "❌ Cancelar"
        ])

        with tab1:
            self.gerar_novo_rm()
        with tab2:
            self.consultar_rm()
        with tab3:
            self.editar_aluno()
        with tab4:
            self.listar_rms()
        with tab5:
            self.transferir_aluno()
        with tab6:
            self.cancelar_matricula()

    def gerar_novo_rm(self):
        """Gera um novo RM para aluno"""
        st.subheader("Gerar Novo RM")

        with st.form("novo_rm_form"):
            col1, col2 = st.columns(2)

            with col1:
                nome = st.text_input("Nome completo *")
                data_nasc = st.date_input("Data de nascimento *")
                cpf = st.text_input("CPF *")
                rg = st.text_input("RG *")
                nome_resp = st.text_input("Nome do responsável *")
                tel_resp = st.text_input("Telefone do responsável *")

            with col2:
                endereco = st.text_area("Endereço completo *")
                turma = st.text_input("Turma *")
                serie = st.selectbox("Série *", ["1º Ano", "2º Ano", "3º Ano", "4º Ano", "5º Ano", "6º Ano", "7º Ano", "8º Ano", "9º Ano", "1ª Série", "2ª Série", "3ª Série"])
                turno = st.selectbox("Turno *", ["Manhã", "Tarde", "Noite"])
                observacoes = st.text_area("Observações")

            submitted = st.form_submit_button("Gerar RM", type="primary")

            if submitted:
                if nome and cpf and rg and nome_resp and endereco and turma:
                    # Gerar RM automaticamente
                    alunos = self.dados.get_alunos()
                    ano_atual = datetime.datetime.now().year
                    novo_numero = len(alunos) + 1
                    rm = f"{ano_atual}{novo_numero:03d}"

                    novo_aluno = Aluno(
                        rm=rm,
                        nome=nome,
                        data_nascimento=data_nasc.strftime("%Y-%m-%d"),
                        cpf=cpf,
                        rg=rg,
                        nome_responsavel=nome_resp,
                        telefone_responsavel=tel_resp,
                        endereco=endereco,
                        turma=turma,
                        serie=serie,
                        turno=turno,
                        observacoes=observacoes
                    )

                    self.dados.salvar_aluno(novo_aluno)
                    st.success(f"✅ Aluno cadastrado com sucesso! RM gerado: {rm}")
                    st.rerun()
                else:
                    st.error("Preencha todos os campos obrigatórios!")

    def consultar_rm(self):
        """Consulta dados de um RM específico"""
        st.subheader("Consultar RM")

        rm = st.text_input("Digite o RM do aluno")

        if rm:
            alunos = self.dados.get_alunos()
            if rm in alunos:
                aluno = alunos[rm]

                st.success(f"✅ Aluno encontrado: {aluno.nome}")

                col1, col2 = st.columns(2)

                with col1:
                    st.markdown("**Dados Pessoais:**")
                    st.write(f"**RM:** {aluno.rm}")
                    st.write(f"**Nome:** {aluno.nome}")
                    st.write(f"**Data de Nascimento:** {aluno.data_nascimento}")
                    st.write(f"**CPF:** {aluno.cpf}")
                    st.write(f"**RG:** {aluno.rg}")

                with col2:
                    st.markdown("**Dados Escolares:**")
                    st.write(f"**Turma:** {aluno.turma}")
                    st.write(f"**Série:** {aluno.serie}")
                    st.write(f"**Turno:** {aluno.turno}")
                    st.write(f"**Situação:** {aluno.situacao}")
                    st.write(f"**Data de Matrícula:** {aluno.data_matricula}")

                st.markdown("**Dados do Responsável:**")
                st.write(f"**Nome:** {aluno.nome_responsavel}")
                st.write(f"**Telefone:** {aluno.telefone_responsavel}")
                st.write(f"**Endereço:** {aluno.endereco}")

                if aluno.observacoes:
                    st.markdown("**Observações:**")
                    st.info(aluno.observacoes)
            else:
                st.error("❌ RM não encontrado!")

    def listar_rms(self):
        """Lista todos os RMs cadastrados"""
        st.subheader("Lista de Alunos - RM")

        alunos = self.dados.get_alunos()

        if alunos:
            # Criar DataFrame para melhor visualização
            data = []
            for rm, aluno in alunos.items():
                data.append({
                    'RM': rm,
                    'Nome': aluno.nome,
                    'Turma': aluno.turma,
                    'Série': aluno.serie,
                    'Turno': aluno.turno,
                    'Situação': aluno.situacao,
                    'Responsável': aluno.nome_responsavel
                })

            df = pd.DataFrame(data)
            st.dataframe(df, use_container_width=True)

            # Estatísticas
            st.markdown("---")
            col1, col2, col3, col4 = st.columns(4)
            with col1:
                st.metric("Total de Alunos", len(alunos))
            with col2:
                ativos = sum(1 for a in alunos.values() if a.situacao == "Ativo")
                st.metric("Alunos Ativos", ativos)
            with col3:
                turmas = len(set(a.turma for a in alunos.values()))
                st.metric("Turmas", turmas)
            with col4:
                series = len(set(a.serie for a in alunos.values()))
                st.metric("Séries", series)
        else:
            st.info("Nenhum aluno cadastrado.")

        # ==================== CLASSES DE DADOS ====================

class TipoDocumento(Enum):
    """Tipos de documentos do sistema"""
    DECLARACAO = "Declaração"
    ATESTADO = "Atestado"
    CONVOCACAO = "Convocação"
    MEMORANDO = "Memorando"
    OFICIO = "Ofício"
    BILHETE = "Bilhete"
    DECRETO = "Decreto"
    COMUNICADO = "Comunicado"

@dataclass
class Aluno:
    """Classe para representar um aluno"""
    rm: str
    nome: str
    data_nascimento: str
    cpf: str
    rg: str
    nome_responsavel: str
    telefone_responsavel: str
    endereco: str
    turma: str
    serie: str
    turno: str
    situacao: str = "Ativo"
    data_matricula: str = ""
    observacoes: str = ""

    def __post_init__(self):
        if not self.data_matricula:
            self.data_matricula = datetime.datetime.now().strftime("%Y-%m-%d")

@dataclass
class Professor:
    """Classe para representar um professor"""
    registro: str
    nome: str
    cpf: str
    rg: str
    email: str
    telefone: str
    endereco: str
    disciplinas: List[str]
    turmas: List[str]
    carga_horaria: int
    situacao: str = "Ativo"
    data_admissao: str = ""
    cargo_acumulado: bool = False
    observacoes: str = ""

    def __post_init__(self):
        if not self.data_admissao:
            self.data_admissao = datetime.datetime.now().strftime("%Y-%m-%d")

@dataclass
class Funcionario:
    """Classe para representar um funcionário"""
    registro: str
    nome: str
    cpf: str
    rg: str
    cargo: str
    setor: str
    email: str
    telefone: str
    endereco: str
    situacao: str = "Ativo"
    data_admissao: str = ""
    observacoes: str = ""

    def __post_init__(self):
        if not self.data_admissao:
            self.data_admissao = datetime.datetime.now().strftime("%Y-%m-%d")

@dataclass
class Prontuario:
    """Classe para representar um prontuário"""
    id: str
    rm_aluno: str
    data: str
    tipo: str  # Médico, Psicológico, Pedagógico
    profissional: str
    descricao: str
    encaminhamentos: str
    confidencial: bool = False

    def __post_init__(self):
        if not self.id:
            self.id = str(uuid.uuid4())[:8]

@dataclass
class Documento:
    """Classe para representar um documento"""
    id: str
    tipo: TipoDocumento
    numero: str
    data_emissao: str
    destinatario: str
    assunto: str
    conteudo: str
    emitente: str
    status: str = "Emitido"

    def __post_init__(self):
        if not self.id:
            self.id = str(uuid.uuid4())[:8]
        if not self.numero:
            self.numero = f"{self.tipo.value[:3].upper()}{random.randint(1000, 9999)}/{datetime.datetime.now().year}"

@dataclass
class Frequencia:
    """Classe para representar frequência"""
    id: str
    rm_aluno: str
    data: str
    presente: bool
    justificativa: str = ""
    atestado: bool = False

    def __post_init__(self):
        if not self.id:
            self.id = str(uuid.uuid4())[:8]

@dataclass
class Livro:
    """Classe para representar um livro da biblioteca"""
    codigo: str
    titulo: str
    autor: str
    editora: str
    ano: int
    isbn: str
    quantidade: int
    disponivel: int
    categoria: str
    localizacao: str

@dataclass
class Transporte:
    """Classe para representar transporte escolar"""
    id: str
    rm_aluno: str
    linha: str
    ponto_embarque: str
    horario_ida: str
    horario_volta: str
    monitor: str
    telefone_emergencia: str
    ativo: bool = True

    def __post_init__(self):
        if not self.id:
            self.id = str(uuid.uuid4())[:8]

# ==================== GERENCIADOR DE DADOS ====================

class GerenciadorDados:
    """Gerenciador central de dados do sistema"""

    def __init__(self, db):
        self.db = db
        self.inicializar_dados_teste()

    def inicializar_dados_teste(self):
        """Inicializa o sistema com dados de teste"""
        # Verificar se já existem dados
        alunos_ref = self.db.collection('alunos')
        if not list(alunos_ref.limit(1).stream()):  # Se não há alunos
            self._criar_dados_teste()

    def _criar_dados_teste(self):
        """Cria dados de teste no Firestore"""
        # Adicionar alunos de teste
        alunos_teste = [
            Aluno("2024001", "João Silva Santos", "2010-03-15", "123.456.789-00",
                  "12.345.678-9", "Maria Silva", "(11) 98765-4321",
                  "Rua A, 123", "5A", "5º Ano", "Manhã"),
            Aluno("2024002", "Ana Paula Costa", "2011-07-22", "987.654.321-00",
                  "98.765.432-1", "Paulo Costa", "(11) 91234-5678",
                  "Rua B, 456", "5A", "5º Ano", "Manhã"),
            Aluno("2024003", "Pedro Oliveira", "2009-11-08", "456.789.123-00",
                  "45.678.912-3", "José Oliveira", "(11) 93456-7890",
                  "Rua C, 789", "7B", "7º Ano", "Tarde"),
        ]
        for aluno in alunos_teste:
            self.db.collection('alunos').document(aluno.rm).set(asdict(aluno))

        # Adicionar professores de teste
        professores_teste = [
            Professor("PROF001", "Maria Eduarda Silva", "111.222.333-44", "11.222.333-4",
                     "maria.silva@escola.com", "(11) 94567-8901", "Rua D, 321",
                     ["Matemática", "Física"], ["5A", "7B"], 40),
            Professor("PROF002", "Carlos Alberto Santos", "222.333.444-55", "22.333.444-5",
                     "carlos.santos@escola.com", "(11) 95678-9012", "Rua E, 654",
                     ["Português", "Literatura"], ["5A", "6A"], 30),
        ]
        for prof in professores_teste:
            self.db.collection('professores').document(prof.registro).set(asdict(prof))

        # Adicionar funcionários de teste
        funcionarios_teste = [
            Funcionario("FUNC001", "José Roberto Lima", "333.444.555-66", "33.444.555-6",
                       "Zelador", "Manutenção", "jose.lima@escola.com", "(11) 96789-0123",
                       "Rua F, 987"),
            Funcionario("FUNC002", "Ana Maria Costa", "444.555.666-77", "44.555.666-7",
                       "Secretária", "Secretaria", "ana.costa@escola.com", "(11) 97890-1234",
                       "Rua G, 147"),
        ]
        for func in funcionarios_teste:
            self.db.collection('funcionarios').document(func.registro).set(asdict(func))

        # Adicionar livros de teste
        livros_teste = [
            Livro("LIV001", "Dom Casmurro", "Machado de Assis", "Editora A", 2020,
                  "978-85-123456-78-9", 5, 3, "Literatura", "Estante A-1"),
            Livro("LIV002", "O Cortiço", "Aluísio Azevedo", "Editora B", 2019,
                  "978-85-234567-89-0", 3, 2, "Literatura", "Estante A-2"),
        ]
        for livro in livros_teste:
            self.db.collection('livros').document(livro.codigo).set(asdict(livro))

    # Métodos para alunos
    def get_alunos(self) -> Dict[str, Aluno]:
        """Obtém todos os alunos"""
        alunos = {}
        for doc in self.db.collection('alunos').stream():
            data = doc.to_dict()
            alunos[doc.id] = Aluno(**data)
        return alunos

    def salvar_aluno(self, aluno: Aluno):
        """Salva um aluno"""
        self.db.collection('alunos').document(aluno.rm).set(asdict(aluno))

    def deletar_aluno(self, rm: str):
        """Deleta um aluno"""
        self.db.collection('alunos').document(rm).delete()

    # Métodos para professores
    def get_professores(self) -> Dict[str, Professor]:
        """Obtém todos os professores"""
        professores = {}
        for doc in self.db.collection('professores').stream():
            data = doc.to_dict()
            professores[doc.id] = Professor(**data)
        return professores

    def salvar_professor(self, professor: Professor):
        """Salva um professor"""
        self.db.collection('professores').document(professor.registro).set(asdict(professor))

    # Métodos para funcionários
    def get_funcionarios(self) -> Dict[str, Funcionario]:
        """Obtém todos os funcionários"""
        funcionarios = {}
        for doc in self.db.collection('funcionarios').stream():
            data = doc.to_dict()
            funcionarios[doc.id] = Funcionario(**data)
        return funcionarios

    def salvar_funcionario(self, funcionario: Funcionario):
        """Salva um funcionário"""
        self.db.collection('funcionarios').document(funcionario.registro).set(asdict(funcionario))

    # Métodos para prontuários
    def get_prontuarios(self) -> List[Prontuario]:
        """Obtém todos os prontuários"""
        prontuarios = []
        for doc in self.db.collection('prontuarios').stream():
            data = doc.to_dict()
            prontuarios.append(Prontuario(**data))
        return prontuarios

    def salvar_prontuario(self, prontuario: Prontuario):
        """Salva um prontuário"""
        self.db.collection('prontuarios').document(prontuario.id).set(asdict(prontuario))

    # Métodos para documentos
    def get_documentos(self) -> List[Documento]:
        """Obtém todos os documentos"""
        documentos = []
        for doc in self.db.collection('documentos').stream():
            data = doc.to_dict()
            # Converter string para TipoDocumento
            data['tipo'] = TipoDocumento(data['tipo'])
            documentos.append(Documento(**data))
        return documentos

    def salvar_documento(self, documento: Documento):
        """Salva um documento"""
        data = asdict(documento)
        data['tipo'] = documento.tipo.value  # Salvar como string
        self.db.collection('documentos').document(documento.id).set(data)

    # Métodos para frequência
    def get_frequencias(self) -> List[Frequencia]:
        """Obtém todas as frequências"""
        frequencias = []
        for doc in self.db.collection('frequencias').stream():
            data = doc.to_dict()
            frequencias.append(Frequencia(**data))
        return frequencias

    def salvar_frequencia(self, frequencia: Frequencia):
        """Salva uma frequência"""
        self.db.collection('frequencias').document(frequencia.id).set(asdict(frequencia))

    # Métodos para livros
    def get_livros(self) -> Dict[str, Livro]:
        """Obtém todos os livros"""
        livros = {}
        for doc in self.db.collection('livros').stream():
            data = doc.to_dict()
            livros[doc.id] = Livro(**data)
        return livros

    def salvar_livro(self, livro: Livro):
        """Salva um livro"""
        self.db.collection('livros').document(livro.codigo).set(asdict(livro))

    # Métodos para transporte
    def get_transportes(self) -> List[Transporte]:
        """Obtém todos os transportes"""
        transportes = []
        for doc in self.db.collection('transportes').stream():
            data = doc.to_dict()
            transportes.append(Transporte(**data))
        return transportes

    def salvar_transporte(self, transporte: Transporte):
        """Salva um transporte"""
        self.db.collection('transportes').document(transporte.id).set(asdict(transporte))

# ==================== CLASSES DE GESTÃO DA DIRETORIA ====================

@dataclass
class RegistroPonto:
    """Registro de ponto de funcionários e professores"""
    id: str
    registro_funcionario: str
    nome: str
    tipo: str  # Professor/Funcionário
    data: str
    hora_entrada: str
    hora_saida: str = ""
    hora_intervalo_inicio: str = ""
    hora_intervalo_fim: str = ""
    horas_trabalhadas: float = 0.0
    justificativa: str = ""
    status: str = "Normal"  # Normal/Atraso/Falta/Abonado/Atestado
    observacoes: str = ""
    
    def __post_init__(self):
        if not self.id:
            self.id = str(uuid.uuid4())[:8]
        self.calcular_horas()
    
    def calcular_horas(self):
        """Calcula total de horas trabalhadas"""
        if self.hora_entrada and self.hora_saida:
            try:
                entrada = datetime.datetime.strptime(self.hora_entrada, "%H:%M")
                saida = datetime.datetime.strptime(self.hora_saida, "%H:%M")
                diff = saida - entrada
                self.horas_trabalhadas = diff.total_seconds() / 3600
                
                # Descontar intervalo se houver
                if self.hora_intervalo_inicio and self.hora_intervalo_fim:
                    intervalo_inicio = datetime.datetime.strptime(self.hora_intervalo_inicio, "%H:%M")
                    intervalo_fim = datetime.datetime.strptime(self.hora_intervalo_fim, "%H:%M")
                    intervalo = intervalo_fim - intervalo_inicio
                    self.horas_trabalhadas -= intervalo.total_seconds() / 3600
            except:
                self.horas_trabalhadas = 0.0

@dataclass
class Ata:
    """Classe para representar atas"""
    id: str
    numero: str
    tipo: str  # Reunião/Conselho/Pedagógica/APMF/Extraordinária
    data: str
    hora_inicio: str
    hora_fim: str
    local: str
    presidente: str
    secretario: str
    participantes: List[str]
    pauta: List[str]
    discussao: str
    deliberacoes: List[str]
    encaminhamentos: List[str]
    anexos: List[str] = field(default_factory=list)
    status: str = "Rascunho"  # Rascunho/Finalizada/Aprovada
    
    def __post_init__(self):
        if not self.id:
            self.id = str(uuid.uuid4())[:8]
        if not self.numero:
            self.numero = f"ATA-{datetime.datetime.now().strftime('%Y%m')}-{random.randint(100, 999)}"

@dataclass
class NotaFiscal:
    """Classe para controle de notas fiscais"""
    id: str
    numero_nf: str
    serie: str
    fornecedor: str
    cnpj_fornecedor: str
    data_emissao: str
    data_entrada: str
    valor_total: float
    descricao: str
    categoria: str  # Material Escolar/Limpeza/Alimentação/Manutenção/Outros
    forma_pagamento: str
    parcelas: int = 1
    status_pagamento: str = "Pendente"  # Pendente/Pago/Parcial
    observacoes: str = ""
    
    def __post_init__(self):
        if not self.id:
            self.id = str(uuid.uuid4())[:8]

@dataclass
class Patrimonio:
    """Classe para controle de patrimônio"""
    id: str
    numero_tombamento: str
    descricao: str
    categoria: str  # Móvel/Equipamento/Eletrônico/Veículo/Imóvel
    marca: str
    modelo: str
    numero_serie: str
    valor_aquisicao: float
    data_aquisicao: str
    localizacao: str
    responsavel: str
    estado: str  # Novo/Bom/Regular/Ruim/Inservível
    em_uso: bool = True
    ultima_manutencao: str = ""
    proxima_manutencao: str = ""
    observacoes: str = ""
    
    def __post_init__(self):
        if not self.id:
            self.id = str(uuid.uuid4())[:8]
        if not self.numero_tombamento:
            self.numero_tombamento = f"TOMB-{datetime.datetime.now().year}-{random.randint(1000, 9999)}"

@dataclass
class ItemEstoque:
    """Classe para itens do estoque"""
    id: str
    codigo: str
    descricao: str
    categoria: str  # Material Escolar/Limpeza/Copa/Escritório/Outros
    unidade: str  # UN/CX/PCT/L/KG
    quantidade_atual: int
    quantidade_minima: int
    quantidade_maxima: int
    valor_unitario: float
    localizacao: str
    fornecedor_preferencial: str = ""
    ultima_entrada: str = ""
    ultima_saida: str = ""
    
    def __post_init__(self):
        import uuid
        if not self.id:
            self.id = str(uuid.uuid4())[:8]
        if not self.codigo:
            self.codigo = f"EST-{random.randint(1000, 9999)}"

@dataclass
class MovimentacaoEstoque:
    """Classe para movimentação de estoque"""
    id: str
    codigo_item: str
    tipo: str  # Entrada/Saída
    quantidade: int
    data: str
    responsavel: str
    motivo: str
    documento: str = ""  # NF, requisição, etc
    observacoes: str = ""
    
    def __post_init__(self):
        if not self.id:
            self.id = str(uuid.uuid4())[:8]

@dataclass
class SolicitacaoMaterial:
    """Classe para solicitações de material"""
    id: str
    numero: str
    solicitante: str
    setor: str
    data_solicitacao: str
    itens: List[Dict[str, any]]  # [{item, quantidade, justificativa}]
    prioridade: str  # Baixa/Normal/Alta/Urgente
    status: str = "Pendente"  # Pendente/Aprovada/Negada/Parcial/Atendida
    data_aprovacao: str = ""
    aprovador: str = ""
    observacoes: str = ""
    
    def __post_init__(self):
        if not self.id:
            self.id = str(uuid.uuid4())[:8]
        if not self.numero:
            self.numero = f"SOL-{datetime.datetime.now().strftime('%Y%m%d')}-{random.randint(100, 999)}"

# ==================== CLASSES DO MÓDULO PROFESSORES ====================

@dataclass
class RegistroPresenca:
    """Registro de presença/falta de aluno"""
    id: str
    rm_aluno: str
    nome_aluno: str
    turma: str
    disciplina: str
    professor: str
    data: str
    hora_aula: str
    presente: bool
    justificativa: str = ""
    tipo_justificativa: str = ""  # Atestado/Declaração/Outros
    compensada: bool = False
    observacoes: str = ""
    
    def __post_init__(self):
        if not self.id:
            self.id = str(uuid.uuid4())[:8]

@dataclass
class CompensacaoFalta:
    """Registro de compensação de faltas"""
    id: str
    rm_aluno: str
    nome_aluno: str
    turma: str
    disciplina: str
    professor: str
    data_falta: str
    data_compensacao: str
    tipo_compensacao: str  # Trabalho/Atividade Extra/Reposição/Outros
    descricao_atividade: str
    carga_horaria_compensada: float
    status: str = "Pendente"  # Pendente/Aprovada/Concluída/Rejeitada
    nota_atividade: float = 0.0
    observacoes: str = ""
    
    def __post_init__(self):
        if not self.id:
            self.id = str(uuid.uuid4())[:8]

@dataclass
class NotaAluno:
    """Registro de notas dos alunos"""
    id: str
    rm_aluno: str
    nome_aluno: str
    turma: str
    disciplina: str
    professor: str
    bimestre: int
    ano_letivo: int
    tipo_avaliacao: str  # Prova/Trabalho/Participação/Simulado/Recuperação
    descricao: str
    data_avaliacao: str
    valor_maximo: float
    nota_obtida: float
    peso: float = 1.0
    observacoes: str = ""
    
    def __post_init__(self):
        if not self.id:
            self.id = str(uuid.uuid4())[:8]
        if not self.ano_letivo:
            self.ano_letivo = datetime.datetime.now().year

@dataclass
class ConteudoAula:
    """Registro de conteúdo ministrado em aula"""
    id: str
    turma: str
    disciplina: str
    professor: str
    data: str
    hora_inicio: str
    hora_fim: str
    numero_aula: int
    bimestre: int
    tema_aula: str
    conteudo_ministrado: str
    objetivos: str
    metodologia: str
    recursos_utilizados: str
    atividades_propostas: str
    observacoes: str = ""
    anexos: List[str] = field(default_factory=list)
    
    def __post_init__(self):
        if not self.id:
            self.id = str(uuid.uuid4())[:8]

@dataclass
class PlanoAula:
    """Plano de aula do professor"""
    id: str
    turma: str
    disciplina: str
    professor: str
    data_planejada: str
    tema: str
    objetivos_gerais: str
    objetivos_especificos: List[str]
    conteudo_programatico: str
    metodologia: str
    recursos_necessarios: List[str]
    avaliacao: str
    bibliografia: List[str]
    duracao_prevista: str
    status: str = "Planejado"  # Planejado/Executado/Cancelado/Adiado
    
    def __post_init__(self):
        if not self.id:
            self.id = str(uuid.uuid4())[:8]

@dataclass
class TurmaInfo:
    """Informações sobre uma turma"""
    codigo: str
    nome: str
    serie: str
    turno: str
    ano_letivo: int
    total_alunos: int
    sala: str
    horario: Dict[str, List[str]]  # {"Segunda": ["07:00-07:50", "07:50-08:40"], ...}

@dataclass
class AlunoProfessor:
    """Dados do aluno para o professor"""
    rm: str
    nome: str
    turma: str
    email_responsavel: str = ""
    telefone_responsavel: str = ""
    observacoes_pedagogicas: str = ""
    necessidades_especiais: str = ""

@dataclass
class LoginAluno:
    """Credenciais de login do aluno"""
    rm: str
    username: str
    password_hash: str
    email: str
    email_responsavel: str
    telefone_responsavel: str
    data_criacao: str
    ultimo_acesso: str = ""
    ativo: bool = True
    primeiro_acesso: bool = True
    tentativas_login: int = 0
    bloqueado: bool = False

    def verificar_senha(self, senha: str) -> bool:
        """Verifica se a senha está correta"""
        senha_hash = hashlib.sha256(senha.encode()).hexdigest()
        return self.password_hash == senha_hash

    def atualizar_senha(self, nova_senha: str):
        """Atualiza a senha do aluno"""
        self.password_hash = hashlib.sha256(nova_senha.encode()).hexdigest()
        self.primeiro_acesso = False

    def registrar_acesso(self):
        """Registra o acesso do aluno"""
        self.ultimo_acesso = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        self.tentativas_login = 0

@dataclass
class BoletimBimestral:
    """Boletim de notas bimestral"""
    rm_aluno: str
    nome_aluno: str
    turma: str
    ano_letivo: int
    bimestre: int
    disciplinas: Dict[str, Dict]  # {disciplina: {notas, media, faltas, situacao}}
    media_geral: float = 0.0
    total_faltas: int = 0
    frequencia_percentual: float = 0.0
    situacao_geral: str = ""
    observacoes: str = ""
    data_emissao: str = ""

    def __post_init__(self):
        if not self.data_emissao:
            self.data_emissao = datetime.datetime.now().strftime("%Y-%m-%d")
        self.calcular_media_geral()

    def calcular_media_geral(self):
        """Calcula a média geral do bimestre"""
        if self.disciplinas:
            medias = [d['media'] for d in self.disciplinas.values() if 'media' in d]
            if medias:
                self.media_geral = sum(medias) / len(medias)

                if self.media_geral >= 7.0:
                    self.situacao_geral = "APROVADO"
                elif self.media_geral >= 5.0:
                    self.situacao_geral = "RECUPERAÇÃO"
                else:
                    self.situacao_geral = "REPROVADO"

@dataclass
class FrequenciaAluno:
    """Registro de frequência do aluno"""
    rm_aluno: str
    nome_aluno: str
    turma: str
    periodo: str  # Diário/Semanal/Mensal/Bimestral
    data_inicio: str
    data_fim: str
    total_aulas: int
    presencas: int
    faltas: int
    faltas_justificadas: int
    percentual_frequencia: float
    situacao: str  # Adequada/Atenção/Crítica
    detalhamento: List[Dict] = field(default_factory=list)

    def __post_init__(self):
        self.calcular_percentual()

    def calcular_percentual(self):
        """Calcula o percentual de frequência"""
        if self.total_aulas > 0:
            self.percentual_frequencia = (self.presencas / self.total_aulas) * 100

            if self.percentual_frequencia >= 75:
                self.situacao = "✅ ADEQUADA"
            elif self.percentual_frequencia >= 60:
                self.situacao = "⚠️ ATENÇÃO"
            else:
                self.situacao = "❌ CRÍTICA"
        else:
            self.percentual_frequencia = 0.0
            self.situacao = "SEM DADOS"

@dataclass
class CarteiraEstudantil:
    """Carteira de estudante digital"""
    rm: str
    nome_aluno: str
    data_nascimento: str
    cpf: str
    rg: str
    turma: str
    serie: str
    turno: str
    ano_letivo: int
    foto_base64: str = ""
    qr_code_base64: str = ""
    data_emissao: str = ""
    data_validade: str = ""
    numero_carteira: str = ""

    def __post_init__(self):
        if not self.data_emissao:
            self.data_emissao = datetime.datetime.now().strftime("%Y-%m-%d")
        if not self.data_validade:
            # Válida até o final do ano letivo
            self.data_validade = f"{self.ano_letivo}-12-31"
        if not self.numero_carteira:
            self.numero_carteira = f"CE{self.ano_letivo}{self.rm}"
        self.gerar_qr_code()

    def gerar_qr_code(self):
        """Gera QR Code com dados da carteira"""
        dados_carteira = f"RM:{self.rm}|Nome:{self.nome_aluno}|Turma:{self.turma}|Ano:{self.ano_letivo}"

        # Gerar QR Code (simulação)
        # Em produção real, usar biblioteca qrcode
        self.qr_code_base64 = f"QR_CODE_{self.numero_carteira}"

@dataclass
class Comunicado:
    """Comunicado da escola para alunos"""
    id: str
    titulo: str
    conteudo: str
    data_publicacao: str
    categoria: str  # Geral/Pedagógico/Administrativo/Evento
    prioridade: str  # Normal/Alta/Urgente
    destinatarios: List[str]  # Lista de RMs ou "TODOS"
    lido: bool = False
    data_leitura: str = ""
    anexos: List[str] = field(default_factory=list)

    def __post_init__(self):
        if not self.id:
            self.id = str(uuid.uuid4())[:8]

@dataclass
class Calendario:
    """Evento do calendário escolar"""
    id: str
    titulo: str
    descricao: str
    data_inicio: str
    data_fim: str
    tipo: str  # Aula/Prova/Feriado/Evento/Reunião
    local: str = ""
    observacoes: str = ""

    def __post_init__(self):
        if not self.id:
            self.id = str(uuid.uuid4())[:8]

@dataclass
class UsoMaterial:
    """Classe para controle de uso de materiais"""
    id: str
    rm_aluno: str
    nome_aluno: str
    turma: str
    serie: str
    material: str
    quantidade: int
    data_uso: str
    hora_uso: str
    finalidade: str
    responsavel_entrega: str
    observacoes: str = ""

    def __post_init__(self):
        if not self.id:
            self.id = str(uuid.uuid4())[:8]

@dataclass
class SolicitacaoMaterialFunc:
    """Classe para solicitações de material por funcionários"""
    id: str
    registro_funcionario: str
    nome_funcionario: str
    cargo: str
    material_solicitado: str
    quantidade_solicitada: int
    quantidade_aprovada: int = 0
    data_solicitacao: str = ""
    data_aprovacao: str = ""
    justificativa: str = ""
    status: str = "Pendente"  # Pendente/Aprovado/Rejeitado
    observacoes: str = ""

    def __post_init__(self):
        if not self.id:
            self.id = str(uuid.uuid4())[:8]

@dataclass
class TransporteAluno:
    """Classe para transporte de alunos"""
    id: str
    rm_aluno: str
    nome_aluno: str
    turma: str
    serie: str
    rota: str
    ponto_embarque: str
    horario_ida: str
    horario_volta: str
    monitor_responsavel: str
    telefone_monitor: str
    ativo: bool = True
    data_inicio: str = ""
    data_fim: str = ""
    observacoes: str = ""

    def __post_init__(self):
        if not self.id:
            self.id = str(uuid.uuid4())[:8]
        if not self.data_inicio:
            self.data_inicio = datetime.datetime.now().strftime("%Y-%m-%d")

@dataclass
class RotaTransporte:
    """Classe para definição de rotas de transporte"""
    id: str
    nome_rota: str
    descricao: str
    pontos_parada: List[str]
    horario_partida: str
    horario_chegada: str
    distancia_km: float
    tempo_estimado: str
    veiculo: str
    motorista: str
    telefone_motorista: str
    capacidade_maxima: int
    alunos_atuais: int = 0
    ativa: bool = True
    observacoes: str = ""

    def __post_init__(self):
        if not self.id:
            self.id = str(uuid.uuid4())[:8]

@dataclass
class ChamadaSerie:
    """Classe para controle de chamada por série"""
    id: str
    serie: str
    turma: str
    data: str
    horario_aula: str
    disciplina: str
    professor: str
    presentes: List[str]  # Lista de RM dos alunos presentes
    ausentes: List[str]   # Lista de RM dos alunos ausentes
    justificadas: List[str]  # Lista de RM dos alunos com falta justificada
    total_alunos: int
    observacoes: str = ""

    def __post_init__(self):
        if not self.id:
            self.id = str(uuid.uuid4())[:8]

@dataclass
class ConsumoMaterial:
    """Classe para controle de consumo de materiais"""
    id: str
    material: str
    categoria: str
    quantidade_consumida: int
    unidade: str
    data_consumo: str
    responsavel: str
    finalidade: str
    local_consumo: str
    observacoes: str = ""

    def __post_init__(self):
        if not self.id:
            self.id = str(uuid.uuid4())[:8]

# ==================== CLASSES DE DADOS DO SUPER USUÁRIO ====================

@dataclass
class UsuarioData:
    """Classe para representar usuários do sistema"""
    id: str
    username: str
    password_hash: str
    email: str
    nome_completo: str
    tipo: str  # SuperUsuario/Diretor/Secretaria/Professor/Aluno/Funcionario
    permissoes: List[str]  # Lista de permissões específicas
    ativo: bool = True
    data_criacao: str = ""
    ultimo_acesso: str = ""
    tentativas_login: int = 0
    bloqueado: bool = False
    observacoes: str = ""

    def __post_init__(self):
        if not self.id:
            self.id = str(uuid.uuid4())[:8]
        if not self.data_criacao:
            self.data_criacao = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    def verificar_senha(self, senha: str) -> bool:
        """Verifica se a senha fornecida está correta"""
        return hashlib.sha256(senha.encode()).hexdigest() == self.password_hash

    def atualizar_senha(self, nova_senha: str):
        """Atualiza a senha do usuário"""
        self.password_hash = hashlib.sha256(nova_senha.encode()).hexdigest()

    def registrar_acesso(self):
        """Registra o último acesso do usuário"""
        self.ultimo_acesso = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        self.tentativas_login = 0  # Resetar tentativas em login bem-sucedido

@dataclass
class LogSistema:
    """Classe para representar logs do sistema"""
    id: str
    usuario: str
    acao: str
    modulo: str
    detalhes: str
    data_hora: str = ""
    ip_address: str = ""
    user_agent: str = ""
    status: str = "Sucesso"  # Sucesso/Erro/Aviso
    nivel: str = "Info"  # Debug/Info/Warning/Error/Critical

    def __post_init__(self):
        if not self.id:
            self.id = str(uuid.uuid4())[:8]
        if not self.data_hora:
            self.data_hora = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")

@dataclass
class ConfiguracaoSistema:
    """Classe para representar configurações do sistema"""
    id: str
    chave: str
    valor: str
    descricao: str
    categoria: str  # Geral/Seguranca/Interface/Backup/Integracao
    tipo: str  # string/int/float/bool/json
    editavel: bool = True
    data_modificacao: str = ""
    modificado_por: str = ""

    def __post_init__(self):
        if not self.id:
            self.id = str(uuid.uuid4())[:8]
        if not self.data_modificacao:
            self.data_modificacao = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")

@dataclass
class PoolMineracao:
    """Classe para representar pools de mineração"""
    id: str
    nome: str
    url: str
    usuario: str
    senha: str
    algoritmo: str
    moeda: str
    ativo: bool = True
    prioridade: int = 1
    hashrate_atual: float = 0.0
    blocos_encontrados: int = 0
    ultima_conexao: str = ""
    observacoes: str = ""

    def __post_init__(self):
        if not self.id:
            self.id = str(uuid.uuid4())[:8]

# ==================== SISTEMA DE GESTÃO DA DIRETORIA ====================

class SistemaDiretoria:
    """Sistema completo de gestão para a Diretoria"""
    
    def __init__(self):
        self.registros_ponto = []
        self.atas = []
        self.notas_fiscais = []
        self.patrimonios = {}
        self.estoque = {}
        self.movimentacoes_estoque = []
        self.solicitacoes_material = []
        self.funcionarios = {}
        self.professores = {}
        self.inicializar_dados_teste()
    
    def inicializar_dados_teste(self):
        """Inicializa dados de teste"""
        # Adicionar alguns funcionários e professores de teste
        self.funcionarios = {
            'FUNC001': {'nome': 'João Silva', 'cargo': 'Zelador', 'horario': '07:00-16:00'},
            'FUNC002': {'nome': 'Maria Santos', 'cargo': 'Secretária', 'horario': '08:00-17:00'},
            'FUNC003': {'nome': 'Pedro Costa', 'cargo': 'Porteiro', 'horario': '06:00-14:00'}
        }
        
        self.professores = {
            'PROF001': {'nome': 'Ana Paula', 'disciplina': 'Matemática', 'carga_horaria': 40},
            'PROF002': {'nome': 'Carlos Alberto', 'disciplina': 'Português', 'carga_horaria': 30},
            'PROF003': {'nome': 'Luciana Ferreira', 'disciplina': 'História', 'carga_horaria': 20}
        }
        
        # Adicionar itens de estoque de teste
        itens_teste = [
            ItemEstoque("", "", "Papel A4", "Material Escolar", "PCT", 50, 10, 100, 25.00, "Almoxarifado"),
            ItemEstoque("", "", "Detergente", "Limpeza", "L", 20, 5, 50, 3.50, "Depósito"),
            ItemEstoque("", "", "Caneta Azul", "Material Escolar", "CX", 10, 5, 30, 35.00, "Almoxarifado"),
            ItemEstoque("", "", "Álcool 70%", "Limpeza", "L", 15, 10, 40, 8.00, "Depósito")
        ]
        
        for item in itens_teste:
            self.estoque[item.codigo] = item
        
        # Adicionar alguns patrimônios de teste
        patrimonios_teste = [
            Patrimonio("", "", "Computador Desktop", "Eletrônico", "Dell", "Optiplex 3080", 
                      "SN123456", 3500.00, "2023-01-15", "Laboratório", "Direção", "Bom"),
            Patrimonio("", "", "Mesa Escolar", "Móvel", "MDF", "ME-001", 
                      "", 250.00, "2022-06-10", "Sala 101", "Direção", "Bom"),
            Patrimonio("", "", "Projetor Multimídia", "Eletrônico", "Epson", "X39", 
                      "EP789456", 2800.00, "2023-03-20", "Sala de Vídeo", "Direção", "Novo")
        ]
        
        for pat in patrimonios_teste:
            self.patrimonios[pat.numero_tombamento] = pat
    
    # ==================== CONTROLE DE PONTO ====================
    
    def controle_ponto_completo(self):
        """Menu completo de controle de ponto"""
        # Remover while True:
        st.header("🕐 Controle de Ponto - Professores e Funcionários")
        col1, col2, col3, col4 = st.columns(4)
        with col1:
            if st.button("🕐 Registrar Entrada", use_container_width=True):
                st.session_state.menu_diretoria = "registrar_entrada"
        with col2:
            if st.button("🕔 Registrar Saída", use_container_width=True):
                st.session_state.menu_diretoria = "registrar_saida"
        with col3:
            if st.button("🍽️ Registrar Intervalo", use_container_width=True):
                st.session_state.menu_diretoria = "registrar_intervalo"
        with col4:
            if st.button("📋 Consultar Ponto", use_container_width=True):
                st.session_state.menu_diretoria = "consultar_ponto"
        # ...existing code...
                if st.button("📊 Relatório Mensal", use_container_width=True):
                    st.session_state.menu_diretoria = "relatorio_mensal"
            with col2:
                if st.button("📈 Relatório Geral", use_container_width=True):
                    st.session_state.menu_diretoria = "relatorio_geral_ponto"
            with col3:
                if st.button("✏️ Ajustar Registro", use_container_width=True):
                    st.session_state.menu_diretoria = "ajustar_registro"
            with col4:
                if st.button("🔙 Voltar", use_container_width=True):
                    return
            
            # Área principal
            if 'menu_diretoria' not in st.session_state:
                st.session_state.menu_diretoria = None
            
            if st.session_state.menu_diretoria == "registrar_entrada":
                self.registrar_entrada()
            elif st.session_state.menu_diretoria == "registrar_saida":
                self.registrar_saida()
            elif st.session_state.menu_diretoria == "registrar_intervalo":
                self.registrar_intervalo()
            elif st.session_state.menu_diretoria == "consultar_ponto":
                self.consultar_ponto_dia()
            elif st.session_state.menu_diretoria == "relatorio_mensal":
                self.relatorio_mensal_individual()
            elif st.session_state.menu_diretoria == "relatorio_geral_ponto":
                self.relatorio_geral_ponto()
            elif st.session_state.menu_diretoria == "ajustar_registro":
                self.ajustar_registro()
    
    def registrar_entrada(self):
        """Registra entrada de funcionário/professor"""
        st.subheader("Registrar Entrada")
        
        col1, col2 = st.columns(2)
        with col1:
            tipo = st.selectbox("Tipo", ["Professor", "Funcionário"])
        
        with col2:
            if tipo == "Professor":
                registro = st.selectbox("Professor", list(self.professores.keys()))
                nome = self.professores[registro]['nome']
            else:
                registro = st.selectbox("Funcionário", list(self.funcionarios.keys()))
                nome = self.funcionarios[registro]['nome']
        
        if st.button("Registrar Entrada"):
            hora_entrada = datetime.datetime.now().strftime("%H:%M")
            data = datetime.datetime.now().strftime("%Y-%m-%d")
            
            # Verificar se já existe registro hoje
            registro_existente = None
            for r in self.registros_ponto:
                if r.registro_funcionario == registro and r.data == data:
                    registro_existente = r
                    break
            
            if registro_existente:
                st.warning(f"Já existe registro de entrada hoje às {registro_existente.hora_entrada}")
                if st.button("Sobrescrever"):
                    registro_existente.hora_entrada = hora_entrada
                    st.success(f"Entrada atualizada: {hora_entrada}")
            else:
                novo_registro = RegistroPonto(
                    id="",
                    registro_funcionario=registro,
                    nome=nome,
                    tipo=tipo,
                    data=data,
                    hora_entrada=hora_entrada,
                    hora_saida=""
                )
                self.registros_ponto.append(novo_registro)
                st.success("Entrada registrada com sucesso!")
    
    def registrar_saida(self):
        """Registra saída de funcionário/professor"""
        st.subheader("Registrar Saída")
        
        registro = st.text_input("Registro")
        
        if st.button("Registrar Saída") and registro:
            data = datetime.datetime.now().strftime("%Y-%m-%d")
            
            # Buscar registro de hoje
            registro_hoje = None
            for r in self.registros_ponto:
                if r.registro_funcionario == registro and r.data == data:
                    registro_hoje = r
                    break
            
            if not registro_hoje:
                st.error("Não há registro de entrada hoje!")
                return
            
            if registro_hoje.hora_saida:
                st.warning(f"Já existe registro de saída hoje às {registro_hoje.hora_saida}")
                if not st.button("Atualizar"):
                    return
            
            hora_saida = datetime.datetime.now().strftime("%H:%M")
            registro_hoje.hora_saida = hora_saida
            registro_hoje.calcular_horas()
            
            st.success(f"Saída registrada com sucesso!")
            st.info(f"Entrada: {registro_hoje.hora_entrada}")
            st.info(f"Saída: {hora_saida}")
            st.info(f"Total de horas: {registro_hoje.horas_trabalhadas:.2f}h")
    
    def consultar_ponto_dia(self):
        """Consulta registros de ponto do dia"""
        st.subheader("Consulta de Ponto do Dia")
        
        data = datetime.datetime.now().strftime("%Y-%m-%d")
        st.info(f"Data: {data}")
        
        registros_dia = [r for r in self.registros_ponto if r.data == data]
        
        if not registros_dia:
            st.info("Nenhum registro encontrado para hoje.")
        else:
            # Criar DataFrame para exibição
            data_registros = []
            for r in registros_dia:
                saida = r.hora_saida if r.hora_saida else "---"
                horas = f"{r.horas_trabalhadas:.2f}h" if r.horas_trabalhadas > 0 else "---"
                data_registros.append({
                    'Registro': r.registro_funcionario,
                    'Nome': r.nome,
                    'Tipo': r.tipo,
                    'Entrada': r.hora_entrada,
                    'Saída': saida,
                    'Horas': horas,
                    'Status': r.status
                })
            
            df = pd.DataFrame(data_registros)
            st.dataframe(df, use_container_width=True)
            
            st.info(f"Total de registros: {len(registros_dia)}")
    
    def relatorio_mensal_individual(self):
        """Gera relatório mensal individual de ponto"""
        st.subheader("Relatório Mensal Individual")
        
        col1, col2, col3 = st.columns(3)
        with col1:
            registro = st.text_input("Registro do funcionário/professor")
        with col2:
            mes = st.selectbox("Mês", [f"{i:02d}" for i in range(1, 13)])
        with col3:
            ano = st.selectbox("Ano", [str(datetime.datetime.now().year + i) for i in range(-1, 2)])
        
        if st.button("Gerar Relatório") and registro:
            # Filtrar registros
            registros_mes = []
            for r in self.registros_ponto:
                if r.registro_funcionario == registro:
                    data_registro = datetime.datetime.strptime(r.data, "%Y-%m-%d")
                    if data_registro.month == int(mes) and data_registro.year == int(ano):
                        registros_mes.append(r)
            
            if not registros_mes:
                st.warning("Nenhum registro encontrado para o período.")
                return
            
            # Ordenar por data
            registros_mes.sort(key=lambda x: x.data)
            
            st.success(f"RELATÓRIO DE PONTO - {mes}/{ano}")
            st.info(f"Funcionário: {registros_mes[0].nome}")
            st.info(f"Registro: {registro}")
            
            # Criar DataFrame
            data_relatorio = []
            total_horas = 0
            total_faltas = 0
            total_atrasos = 0
            
            for r in registros_mes:
                data_obj = datetime.datetime.strptime(r.data, "%Y-%m-%d")
                dia_semana = ['Seg', 'Ter', 'Qua', 'Qui', 'Sex', 'Sáb', 'Dom'][data_obj.weekday()]
                
                intervalo = ""
                if r.hora_intervalo_inicio and r.hora_intervalo_fim:
                    intervalo = f"{r.hora_intervalo_inicio}-{r.hora_intervalo_fim}"
                
                saida = r.hora_saida if r.hora_saida else "---"
                horas = f"{r.horas_trabalhadas:.2f}" if r.horas_trabalhadas > 0 else "---"
                
                data_relatorio.append({
                    'Data': data_obj.strftime('%d/%m/%Y'),
                    'Dia': dia_semana,
                    'Entrada': r.hora_entrada,
                    'Intervalo': intervalo,
                    'Saída': saida,
                    'Horas': horas,
                    'Status': r.status
                })
                
                if r.horas_trabalhadas > 0:
                    total_horas += r.horas_trabalhadas
                if r.status == "Falta":
                    total_faltas += 1
                if r.status == "Atraso":
                    total_atrasos += 1
            
            df = pd.DataFrame(data_relatorio)
            st.dataframe(df, use_container_width=True)
            
            col1, col2, col3, col4 = st.columns(4)
            with col1:
                st.metric("Total de Horas", f"{total_horas:.2f}h")
            with col2:
                st.metric("Total de Faltas", total_faltas)
            with col3:
                st.metric("Total de Atrasos", total_atrasos)
            with col4:
                st.metric("Dias Trabalhados", len([r for r in registros_mes if r.status in ['Normal', 'Atraso']]))
    
    # ==================== ATAS DE REUNIÃO ====================
    
    def gerenciar_atas(self):
        """Gerencia atas de reunião"""
        # Remover while True:
        st.header("📋 Gerenciamento de Atas")
        
        col1, col2, col3, col4, col5 = st.columns(5)
        with col1:
            if st.button("📝 Nova Ata", use_container_width=True):
                st.session_state.menu_diretoria = "nova_ata"
        with col2:
            if st.button("📄 Ata Geral", use_container_width=True):
                st.session_state.menu_diretoria = "ata_geral"
        with col3:
            if st.button("📋 Listar Atas", use_container_width=True):
                st.session_state.menu_diretoria = "listar_atas"
        with col4:
            if st.button("🔍 Buscar Ata", use_container_width=True):
                st.session_state.menu_diretoria = "buscar_ata"
        with col5:
            if st.button("🔙 Voltar", use_container_width=True):
                return
        
        if 'menu_diretoria' not in st.session_state:
            st.session_state.menu_diretoria = None
        
        if st.session_state.menu_diretoria == "nova_ata":
            self.criar_ata_reuniao()
        elif st.session_state.menu_diretoria == "ata_geral":
            self.criar_ata_geral()
        elif st.session_state.menu_diretoria == "listar_atas":
            self.listar_atas()
        elif st.session_state.menu_diretoria == "buscar_ata":
            self.buscar_ata()
    
    def criar_ata_reuniao(self):
        """Cria nova ata de reunião"""
        st.subheader("Nova Ata de Reunião")
        
        with st.form("ata_form"):
            col1, col2 = st.columns(2)
            with col1:
                tipo = st.selectbox("Tipo de reunião", ["Reunião", "Conselho", "Pedagógica", "APMF", "Extraordinária"])
                data = st.date_input("Data")
                hora_inicio = st.time_input("Hora de início")
                local = st.text_input("Local")
            
            with col2:
                presidente = st.text_input("Presidente")
                secretario = st.text_input("Secretário(a)")
                hora_fim = st.time_input("Hora de fim")
            
            participantes = st.text_area("Participantes (um por linha)")
            
            pauta = st.text_area("Pauta (um item por linha)")
            
            discussao = st.text_area("Discussão")
            
            deliberacoes = st.text_area("Deliberações (uma por linha)")
            
            encaminhamentos = st.text_area("Encaminhamentos (um por linha)")
            
            submitted = st.form_submit_button("Criar Ata")
            
            if submitted:
                nova_ata = Ata(
                    id="",
                    numero="",
                    tipo=tipo,
                    data=data.strftime("%d/%m/%Y"),
                    hora_inicio=hora_inicio.strftime("%H:%M"),
                    hora_fim=hora_fim.strftime("%H:%M"),
                    local=local,
                    presidente=presidente,
                    secretario=secretario,
                    participantes=[p.strip() for p in participantes.split('\n') if p.strip()],
                    pauta=[p.strip() for p in pauta.split('\n') if p.strip()],
                    discussao=discussao,
                    deliberacoes=[d.strip() for d in deliberacoes.split('\n') if d.strip()],
                    encaminhamentos=[e.strip() for e in encaminhamentos.split('\n') if e.strip()],
                    status="Rascunho"
                )
                
                self.atas.append(nova_ata)
                st.success(f"Ata criada com sucesso! Número: {nova_ata.numero}")
                
                # Mostrar preview da ata
                with st.expander("Preview da Ata"):
                    st.code(self.gerar_documento_ata_texto(nova_ata), language="text")
    
    def gerar_documento_ata_texto(self, ata):
        """Gera documento formatado da ata"""
        documento = f"""
ESCOLA ESTADUAL MODELO
ATA DE REUNIÃO

ATA Nº: {ata.numero}
TIPO: {ata.tipo}
DATA: {ata.data}
HORÁRIO: {ata.hora_inicio} às {ata.hora_fim}
LOCAL: {ata.local}

PRESIDENTE: {ata.presidente}
SECRETÁRIO(A): {ata.secretario}

PARTICIPANTES:
{chr(10).join(['• ' + p for p in ata.participantes])}

PAUTA:
{chr(10).join(ata.pauta)}

DISCUSSÃO:
{ata.discussao}

DELIBERAÇÕES:
{chr(10).join(['• ' + d for d in ata.deliberacoes]) if ata.deliberacoes else 'Sem deliberações'}

ENCAMINHAMENTOS:
{chr(10).join(['• ' + e for e in ata.encaminhamentos]) if ata.encaminhamentos else 'Sem encaminhamentos'}

Nada mais havendo a tratar, foi encerrada a reunião e eu, {ata.secretario}, 
lavrei a presente ata que, após lida e aprovada, será assinada por todos os presentes.

ASSINATURAS:
"""
        return documento
    
    def listar_atas(self):
        """Lista todas as atas"""
        st.subheader("Lista de Atas")
        
        if not self.atas:
            st.info("Nenhuma ata cadastrada.")
            return
        
        # Criar DataFrame
        data_atas = []
        total_valor = 0
        for ata in self.atas:
            data_atas.append({
                'Número': ata.numero,
                'Tipo': ata.tipo,
                'Data': ata.data,
                'Local': ata.local,
                'Status': ata.status,
                'Participantes': len(ata.participantes)
            })
            total_valor += ata.valor_total
        
        df = pd.DataFrame(data_atas)
        st.dataframe(df, use_container_width=True)
        
        # Mostrar detalhes de um plano selecionado
        if st.button("Ver Detalhes da Ata"):
            st.write("### Detalhes da Ata Selecionada")
            # Em produção, implementar seleção específica
    
    def relatorio_mensal_individual(self):
        """Gera relatório mensal individual de ponto"""
        st.subheader("Relatório Mensal Individual")
        
        col1, col2, col3 = st.columns(3)
        with col1:
            registro = st.text_input("Registro do funcionário/professor")
        with col2:
            mes = st.selectbox("Mês", [f"{i:02d}" for i in range(1, 13)])
        with col3:
            ano = st.selectbox("Ano", [str(datetime.datetime.now().year + i) for i in range(-1, 2)])
        
        if st.button("Gerar Relatório") and registro:
            # Filtrar registros
            registros_mes = []
            for r in self.registros_ponto:
                if r.registro_funcionario == registro:
                    data_registro = datetime.datetime.strptime(r.data, "%Y-%m-%d")
                    if data_registro.month == int(mes) and data_registro.year == int(ano):
                        registros_mes.append(r)
            
            if not registros_mes:
                st.warning("Nenhum registro encontrado para o período.")
                return
            
            # Ordenar por data
            registros_mes.sort(key=lambda x: x.data)
            
            st.success(f"RELATÓRIO DE PONTO - {mes}/{ano}")
            st.info(f"Funcionário: {registros_mes[0].nome}")
            st.info(f"Registro: {registro}")
            
            # Criar DataFrame
            data_relatorio = []
            total_horas = 0
            total_faltas = 0
            total_atrasos = 0
            
            for r in registros_mes:
                data_obj = datetime.datetime.strptime(r.data, "%Y-%m-%d")
                dia_semana = ['Seg', 'Ter', 'Qua', 'Qui', 'Sex', 'Sáb', 'Dom'][data_obj.weekday()]
                
                intervalo = ""
                if r.hora_intervalo_inicio and r.hora_intervalo_fim:
                    intervalo = f"{r.hora_intervalo_inicio}-{r.hora_intervalo_fim}"
                
                saida = r.hora_saida if r.hora_saida else "---"
                horas = f"{r.horas_trabalhadas:.2f}" if r.horas_trabalhadas > 0 else "---"
                
                data_relatorio.append({
                    'Data': data_obj.strftime('%d/%m/%Y'),
                    'Dia': dia_semana,
                    'Entrada': r.hora_entrada,
                    'Intervalo': intervalo,
                    'Saída': saida,
                    'Horas': horas,
                    'Status': r.status
                })
                
                if r.horas_trabalhadas > 0:
                    total_horas += r.horas_trabalhadas
                if r.status == "Falta":
                    total_faltas += 1
                if r.status == "Atraso":
                    total_atrasos += 1
            
            df = pd.DataFrame(data_relatorio)
            st.dataframe(df, use_container_width=True)
            
            col1, col2, col3, col4 = st.columns(4)
            with col1:
                st.metric("Total de Horas", f"{total_horas:.2f}h")
            with col2:
                st.metric("Total de Faltas", total_faltas)
            with col3:
                st.metric("Total de Atrasos", total_atrasos)
            with col4:
                st.metric("Dias Trabalhados", len([r for r in registros_mes if r.status in ['Normal', 'Atraso']]))
    
    # ==================== ATAS DE REUNIÃO ====================
    
    def gerenciar_atas(self):
        """Gerencia atas de reunião"""
        st.header("📋 Gerenciamento de Atas")
        
        col1, col2, col3, col4, col5 = st.columns(5)
        with col1:
            if st.button("📝 Nova Ata", use_container_width=True):
                st.session_state.menu_diretoria = "nova_ata"
        with col2:
            if st.button("📄 Ata Geral", use_container_width=True):
                st.session_state.menu_diretoria = "ata_geral"
        with col3:
            if st.button("📋 Listar Atas", use_container_width=True):
                st.session_state.menu_diretoria = "listar_atas"
        with col4:
            if st.button("🔍 Buscar Ata", use_container_width=True):
                st.session_state.menu_diretoria = "buscar_ata"
        with col5:
            if st.button("🔙 Voltar", use_container_width=True):
                return
        
        if 'menu_diretoria' not in st.session_state:
            st.session_state.menu_diretoria = None
        
        if st.session_state.menu_diretoria == "nova_ata":
            self.criar_ata_reuniao()
        elif st.session_state.menu_diretoria == "ata_geral":
            self.criar_ata_geral()
        elif st.session_state.menu_diretoria == "listar_atas":
            self.listar_atas()
        elif st.session_state.menu_diretoria == "buscar_ata":
            self.buscar_ata()
    
    def criar_ata_reuniao(self):
        """Cria nova ata de reunião"""
        st.subheader("Nova Ata de Reunião")
        
        with st.form("ata_form"):
            col1, col2 = st.columns(2)
            with col1:
                tipo = st.selectbox("Tipo de reunião", ["Reunião", "Conselho", "Pedagógica", "APMF", "Extraordinária"])
                data = st.date_input("Data")
                hora_inicio = st.time_input("Hora de início")
                local = st.text_input("Local")
            
            with col2:
                presidente = st.text_input("Presidente")
                secretario = st.text_input("Secretário(a)")
                hora_fim = st.time_input("Hora de fim")
            
            participantes = st.text_area("Participantes (um por linha)")
            
            pauta = st.text_area("Pauta (um item por linha)")
            
            discussao = st.text_area("Discussão")
            
            deliberacoes = st.text_area("Deliberações (uma por linha)")
            
            encaminhamentos = st.text_area("Encaminhamentos (um por linha)")
            
            submitted = st.form_submit_button("Criar Ata")
            
            if submitted:
                nova_ata = Ata(
                    id="",
                    numero="",
                    tipo=tipo,
                    data=data.strftime("%d/%m/%Y"),
                    hora_inicio=hora_inicio.strftime("%H:%M"),
                    hora_fim=hora_fim.strftime("%H:%M"),
                    local=local,
                    presidente=presidente,
                    secretario=secretario,
                    participantes=[p.strip() for p in participantes.split('\n') if p.strip()],
                    pauta=[p.strip() for p in pauta.split('\n') if p.strip()],
                    discussao=discussao,
                    deliberacoes=[d.strip() for d in deliberacoes.split('\n') if d.strip()],
                    encaminhamentos=[e.strip() for e in encaminhamentos.split('\n') if e.strip()],
                    status="Rascunho"
                )
                
                self.atas.append(nova_ata)
                st.success(f"Ata criada com sucesso! Número: {nova_ata.numero}")
                
                # Mostrar preview da ata
                with st.expander("Preview da Ata"):
                    st.code(self.gerar_documento_ata_texto(nova_ata), language="text")
    
    def gerar_documento_ata_texto(self, ata):
        """Gera documento formatado da ata"""
        documento = f"""
ESCOLA ESTADUAL MODELO
ATA DE REUNIÃO

ATA Nº: {ata.numero}
TIPO: {ata.tipo}
DATA: {ata.data}
HORÁRIO: {ata.hora_inicio} às {ata.hora_fim}
LOCAL: {ata.local}

PRESIDENTE: {ata.presidente}
SECRETÁRIO(A): {ata.secretario}

PARTICIPANTES:
{chr(10).join(['• ' + p for p in ata.participantes])}

PAUTA:
{chr(10).join(ata.pauta)}

DISCUSSÃO:
{ata.discussao}

DELIBERAÇÕES:
{chr(10).join(['• ' + d for d in ata.deliberacoes]) if ata.deliberacoes else 'Sem deliberações'}

ENCAMINHAMENTOS:
{chr(10).join(['• ' + e for e in ata.encaminhamentos]) if ata.encaminhamentos else 'Sem encaminhamentos'}

Nada mais havendo a tratar, foi encerrada a reunião e eu, {ata.secretario}, 
lavrei a presente ata que, após lida e aprovada, será assinada por todos os presentes.

ASSINATURAS:
"""
        return documento
    
    def criar_oficio(self):
        """Cria novo ofício"""
        st.subheader("Criar Ofício")
        
        with st.form("oficio_form"):
            numero = f"OF.{datetime.datetime.now().year}/{random.randint(1, 999):03d}"
            st.text_input("Número", value=numero, disabled=True)
            
            col1, col2 = st.columns(2)
            with col1:
                nome_dest = st.text_input("Nome do destinatário")
                cargo_dest = st.text_input("Cargo")
                instituicao_dest = st.text_input("Instituição")
            
            with col2:
                endereco_dest = st.text_area("Endereço completo")
                cidade_dest = st.text_input("Cidade/UF")
                assunto = st.text_input("Assunto")
            
            referencia = st.text_input("Referência (opcional)")
            conteudo = st.text_area("Conteúdo do ofício", height=200)
            
            submitted = st.form_submit_button("Gerar Ofício")
            
            if submitted and nome_dest and cargo_dest and instituicao_dest and endereco_dest and cidade_dest and assunto and conteudo:
                data = datetime.datetime.now().strftime("%d de %B de %Y")
                
                documento = f"""
{'='*90}
                           ESCOLA ESTADUAL MODELO
                    Rua Principal, 123 - Centro - Cidade/UF
                       Tel: (00) 0000-0000 - CNPJ: 00.000.000/0001-00
{'='*90}

Ofício nº {numero}                                    {data}

A Sua Senhoria o(a) Senhor(a)
{nome_dest}
{cargo_dest}
{instituicao_dest}
{endereco_dest}
{cidade_dest}

Assunto: {assunto}
{"Ref.: " + referencia if referencia else ""}

Prezado(a) Senhor(a),

{conteudo}

        Sendo o que tínhamos para o momento, colocamo-nos à disposição para 
quaisquer esclarecimentos que se fizerem necessários.

        Atenciosamente,


                              _______________________________
                                      Diretor(a) Escolar
                                  Escola Estadual Modelo

{'='*90}
"""
                
                st.success("✅ Ofício gerado com sucesso!")
                st.code(documento, language="text")
                
                # Opção para download
                st.download_button(
                    label="📥 Baixar Ofício",
                    data=documento,
                    file_name=f"oficio_{numero.replace('/', '_')}.txt",
                    mime="text/plain"
                )
    
    def listar_documentos(self):
        """Lista documentos criados"""
        st.subheader("Documentos Criados")
        st.info("📝 Funcionalidade em desenvolvimento - documentos serão listados aqui quando criados.")

    def gerenciar_rm(self):
        """Gerenciamento de Registro de Matrícula (RM)"""
        st.header("📝 Gerenciamento de RM - Registro de Matrícula")

        tab1, tab2, tab3, tab4, tab5, tab6 = st.tabs([
            "➕ Novo RM", "🔍 Consultar", "✏️ Editar", "📋 Listar", "🔄 Transferir", "❌ Cancelar"
        ])

        with tab1:
            self.gerar_novo_rm()
        with tab2:
            self.consultar_rm()
        with tab3:
            self.editar_aluno()
        with tab4:
            self.listar_rms()
        with tab5:
            self.transferir_aluno()
        with tab6:
            self.cancelar_matricula()

    def gerar_novo_rm(self):
        """Gera um novo RM para aluno"""
        st.subheader("Gerar Novo RM")

        with st.form("novo_rm_form"):
            col1, col2 = st.columns(2)

            with col1:
                nome = st.text_input("Nome completo *")
                data_nasc = st.date_input("Data de nascimento *")
                cpf = st.text_input("CPF *")
                rg = st.text_input("RG *")
                nome_resp = st.text_input("Nome do responsável *")
                tel_resp = st.text_input("Telefone do responsável *")

            with col2:
                endereco = st.text_area("Endereço completo *")
                turma = st.text_input("Turma *")
                serie = st.selectbox("Série *", ["1º Ano", "2º Ano", "3º Ano", "4º Ano", "5º Ano", "6º Ano", "7º Ano", "8º Ano", "9º Ano", "1ª Série", "2ª Série", "3ª Série"])
                turno = st.selectbox("Turno *", ["Manhã", "Tarde", "Noite"])
                observacoes = st.text_area("Observações")

            submitted = st.form_submit_button("Gerar RM", type="primary")

            if submitted:
                if nome and cpf and rg and nome_resp and endereco and turma:
                    # Gerar RM automaticamente
                    alunos = self.dados.get_alunos()
                    ano_atual = datetime.datetime.now().year
                    novo_numero = len(alunos) + 1
                    rm = f"{ano_atual}{novo_numero:03d}"

                    novo_aluno = Aluno(
                        rm=rm,
                        nome=nome,
                        data_nascimento=data_nasc.strftime("%Y-%m-%d"),
                        cpf=cpf,
                        rg=rg,
                        nome_responsavel=nome_resp,
                        telefone_responsavel=tel_resp,
                        endereco=endereco,
                        turma=turma,
                        serie=serie,
                        turno=turno,
                        observacoes=observacoes
                    )

                    self.dados.salvar_aluno(novo_aluno)
                    st.success(f"✅ Aluno cadastrado com sucesso! RM gerado: {rm}")
                    st.rerun()
                else:
                    st.error("Preencha todos os campos obrigatórios!")

    def consultar_rm(self):
        """Consulta dados de um RM específico"""
        st.subheader("Consultar RM")

        rm = st.text_input("Digite o RM do aluno")

        if rm:
            alunos = self.dados.get_alunos()
            if rm in alunos:
                aluno = alunos[rm]

                st.success(f"✅ Aluno encontrado: {aluno.nome}")

                col1, col2 = st.columns(2)

                with col1:
                    st.markdown("**Dados Pessoais:**")
                    st.write(f"**RM:** {aluno.rm}")
                    st.write(f"**Nome:** {aluno.nome}")
                    st.write(f"**Data de Nascimento:** {aluno.data_nascimento}")
                    st.write(f"**CPF:** {aluno.cpf}")
                    st.write(f"**RG:** {aluno.rg}")

                with col2:
                    st.markdown("**Dados Escolares:**")
                    st.write(f"**Turma:** {aluno.turma}")
                    st.write(f"**Série:** {aluno.serie}")
                    st.write(f"**Turno:** {aluno.turno}")
                    st.write(f"**Situação:** {aluno.situacao}")
                    st.write(f"**Data de Matrícula:** {aluno.data_matricula}")

                st.markdown("**Dados do Responsável:**")
                st.write(f"**Nome:** {aluno.nome_responsavel}")
                st.write(f"**Telefone:** {aluno.telefone_responsavel}")
                st.write(f"**Endereço:** {aluno.endereco}")

                if aluno.observacoes:
                    st.markdown("**Observações:**")
                    st.info(aluno.observacoes)
            else:
                st.error("❌ RM não encontrado!")

    def listar_rms(self):
        """Lista todos os RMs cadastrados"""
        st.subheader("Lista de Alunos - RM")

        alunos = self.dados.get_alunos()

        if alunos:
            # Criar DataFrame para melhor visualização
            data = []
            for rm, aluno in alunos.items():
                data.append({
                    'RM': rm,
                    'Nome': aluno.nome,
                    'Turma': aluno.turma,
                    'Série': aluno.serie,
                    'Turno': aluno.turno,
                    'Situação': aluno.situacao,
                    'Responsável': aluno.nome_responsavel
                })

            df = pd.DataFrame(data)
            st.dataframe(df, use_container_width=True)

            # Estatísticas
            st.markdown("---")
            col1, col2, col3, col4 = st.columns(4)
            with col1:
                st.metric("Total de Alunos", len(alunos))
            with col2:
                ativos = sum(1 for a in alunos.values() if a.situacao == "Ativo")
                st.metric("Alunos Ativos", ativos)
            with col3:
                turmas = len(set(a.turma for a in alunos.values()))
                st.metric("Turmas", turmas)
            with col4:
                series = len(set(a.serie for a in alunos.values()))
                st.metric("Séries", series)
        else:
            st.info("Nenhum aluno cadastrado.")

        # ==================== CLASSES DE DADOS ====================

class TipoDocumento(Enum):
    """Tipos de documentos do sistema"""
    DECLARACAO = "Declaração"
    ATESTADO = "Atestado"
    CONVOCACAO = "Convocação"
    MEMORANDO = "Memorando"
    OFICIO = "Ofício"
    BILHETE = "Bilhete"
    DECRETO = "Decreto"
    COMUNICADO = "Comunicado"

@dataclass
class Aluno:
    """Classe para representar um aluno"""
    rm: str
    nome: str
    data_nascimento: str
    cpf: str
    rg: str
    nome_responsavel: str
    telefone_responsavel: str
    endereco: str
    turma: str
    serie: str
    turno: str
    situacao: str = "Ativo"
    data_matricula: str = ""
    observacoes: str = ""

    def __post_init__(self):
        if not self.data_matricula:
            self.data_matricula = datetime.datetime.now().strftime("%Y-%m-%d")

@dataclass
class Professor:
    """Classe para representar um professor"""
    registro: str
    nome: str
    cpf: str
    rg: str
    email: str
    telefone: str
    endereco: str
    disciplinas: List[str]
    turmas: List[str]
    carga_horaria: int
    situacao: str = "Ativo"
    data_admissao: str = ""
    cargo_acumulado: bool = False
    observacoes: str = ""

    def __post_init__(self):
        if not self.data_admissao:
            self.data_admissao = datetime.datetime.now().strftime("%Y-%m-%d")

@dataclass
class Funcionario:
    """Classe para representar um funcionário"""
    registro: str
    nome: str
    cpf: str
    rg: str
    cargo: str
    setor: str
    email: str
    telefone: str
    endereco: str
    situacao: str = "Ativo"
    data_admissao: str = ""
    observacoes: str = ""

    def __post_init__(self):
        if not self.data_admissao:
            self.data_admissao = datetime.datetime.now().strftime("%Y-%m-%d")

@dataclass
class Prontuario:
    """Classe para representar um prontuário"""
    id: str
    rm_aluno: str
    data: str
    tipo: str  # Médico, Psicológico, Pedagógico
    profissional: str
    descricao: str
    encaminhamentos: str
    confidencial: bool = False

    def __post_init__(self):
        if not self.id:
            self.id = str(uuid.uuid4())[:8]

@dataclass
class Documento:
    """Classe para representar um documento"""
    id: str
    tipo: TipoDocumento
    numero: str
    data_emissao: str
    destinatario: str
    assunto: str
    conteudo: str
    emitente: str
    status: str = "Emitido"

    def __post_init__(self):
        if not self.id:
            self.id = str(uuid.uuid4())[:8]
        if not self.numero:
            self.numero = f"{self.tipo.value[:3].upper()}{random.randint(1000, 9999)}/{datetime.datetime.now().year}"

@dataclass
class Frequencia:
    """Classe para representar frequência"""
    id: str
    rm_aluno: str
    data: str
    presente: bool
    justificativa: str = ""
    atestado: bool = False

    def __post_init__(self):
        if not self.id:
            self.id = str(uuid.uuid4())[:8]

@dataclass
class Livro:
    """Classe para representar um livro da biblioteca"""
    codigo: str
    titulo: str
    autor: str
    editora: str
    ano: int
    isbn: str
    quantidade: int
    disponivel: int
    categoria: str
    localizacao: str

@dataclass
class Transporte:
    """Classe para representar transporte escolar"""
    id: str
    rm_aluno: str
    linha: str
    ponto_embarque: str
    horario_ida: str
    horario_volta: str
    monitor: str
    telefone_emergencia: str
    ativo: bool = True

    def __post_init__(self):
        if not self.id:
            self.id = str(uuid.uuid4())[:8]

# ==================== GERENCIADOR DE DADOS ====================

class GerenciadorDados:
    """Gerenciador central de dados do sistema"""

    def __init__(self, db):
        self.db = db
        self.inicializar_dados_teste()

    def inicializar_dados_teste(self):
        """Inicializa o sistema com dados de teste"""
        # Verificar se já existem dados
        alunos_ref = self.db.collection('alunos')
        if not list(alunos_ref.limit(1).stream()):  # Se não há alunos
            self._criar_dados_teste()

    def _criar_dados_teste(self):
        """Cria dados de teste no Firestore"""
        # Adicionar alunos de teste
        alunos_teste = [
            Aluno("2024001", "João Silva Santos", "2010-03-15", "123.456.789-00",
                  "12.345.678-9", "Maria Silva", "(11) 98765-4321",
                  "Rua A, 123", "5A", "5º Ano", "Manhã"),
            Aluno("2024002", "Ana Paula Costa", "2011-07-22", "987.654.321-00",
                  "98.765.432-1", "Paulo Costa", "(11) 91234-5678",
                  "Rua B, 456", "5A", "5º Ano", "Manhã"),
            Aluno("2024003", "Pedro Oliveira", "2009-11-08", "456.789.123-00",
                  "45.678.912-3", "José Oliveira", "(11) 93456-7890",
                  "Rua C, 789", "7B", "7º Ano", "Tarde"),
        ]
        for aluno in alunos_teste:
            self.db.collection('alunos').document(aluno.rm).set(asdict(aluno))

        # Adicionar professores de teste
        professores_teste = [
            Professor("PROF001", "Maria Eduarda Silva", "111.222.333-44", "11.222.333-4",
                     "maria.silva@escola.com", "(11) 94567-8901", "Rua D, 321",
                     ["Matemática", "Física"], ["5A", "7B"], 40),
            Professor("PROF002", "Carlos Alberto Santos", "222.333.444-55", "22.333.444-5",
                     "carlos.santos@escola.com", "(11) 95678-9012", "Rua E, 654",
                     ["Português", "Literatura"], ["5A", "6A"], 30),
        ]
        for prof in professores_teste:
            self.db.collection('professores').document(prof.registro).set(asdict(prof))

        # Adicionar funcionários de teste
        funcionarios_teste = [
            Funcionario("FUNC001", "José Roberto Lima", "333.444.555-66", "33.444.555-6",
                       "Zelador", "Manutenção", "jose.lima@escola.com", "(11) 96789-0123",
                       "Rua F, 987"),
            Funcionario("FUNC002", "Ana Maria Costa", "444.555.666-77", "44.555.666-7",
                       "Secretária", "Secretaria", "ana.costa@escola.com", "(11) 97890-1234",
                       "Rua G, 147"),
        ]
        for func in funcionarios_teste:
            self.db.collection('funcionarios').document(func.registro).set(asdict(func))

        # Adicionar livros de teste
        livros_teste = [
            Livro("LIV001", "Dom Casmurro", "Machado de Assis", "Editora A", 2020,
                  "978-85-123456-78-9", 5, 3, "Literatura", "Estante A-1"),
            Livro("LIV002", "O Cortiço", "Aluísio Azevedo", "Editora B", 2019,
                  "978-85-234567-89-0", 3, 2, "Literatura", "Estante A-2"),
        ]
        for livro in livros_teste:
            self.db.collection('livros').document(livro.codigo).set(asdict(livro))

    # Métodos para alunos
    def get_alunos(self) -> Dict[str, Aluno]:
        """Obtém todos os alunos"""
        alunos = {}
        for doc in self.db.collection('alunos').stream():
            data = doc.to_dict()
            alunos[doc.id] = Aluno(**data)
        return alunos

    def salvar_aluno(self, aluno: Aluno):
        """Salva um aluno"""
        self.db.collection('alunos').document(aluno.rm).set(asdict(aluno))

    def deletar_aluno(self, rm: str):
        """Deleta um aluno"""
        self.db.collection('alunos').document(rm).delete()

    # Métodos para professores
    def get_professores(self) -> Dict[str, Professor]:
        """Obtém todos os professores"""
        professores = {}
        for doc in self.db.collection('professores').stream():
            data = doc.to_dict()
            professores[doc.id] = Professor(**data)
        return professores

    def salvar_professor(self, professor: Professor):
        """Salva um professor"""
        self.db.collection('professores').document(professor.registro).set(asdict(professor))

    # Métodos para funcionários
    def get_funcionarios(self) -> Dict[str, Funcionario]:
        """Obtém todos os funcionários"""
        funcionarios = {}
        for doc in self.db.collection('funcionarios').stream():
            data = doc.to_dict()
            funcionarios[doc.id] = Funcionario(**data)
        return funcionarios

    def salvar_funcionario(self, funcionario: Funcionario):
        """Salva um funcionário"""
        self.db.collection('funcionarios').document(funcionario.registro).set(asdict(funcionario))

    # Métodos para prontuários
    def get_prontuarios(self) -> List[Prontuario]:
        """Obtém todos os prontuários"""
        prontuarios = []
        for doc in self.db.collection('prontuarios').stream():
            data = doc.to_dict()
            prontuarios.append(Prontuario(**data))
        return prontuarios

    def salvar_prontuario(self, prontuario: Prontuario):
        """Salva um prontuário"""
        self.db.collection('prontuarios').document(prontuario.id).set(asdict(prontuario))

    # Métodos para documentos
    def get_documentos(self) -> List[Documento]:
        """Obtém todos os documentos"""
        documentos = []
        for doc in self.db.collection('documentos').stream():
            data = doc.to_dict()
            # Converter string para TipoDocumento
            data['tipo'] = TipoDocumento(data['tipo'])
            documentos.append(Documento(**data))
        return documentos

    def salvar_documento(self, documento: Documento):
        """Salva um documento"""
        data = asdict(documento)
        data['tipo'] = documento.tipo.value  # Salvar como string
        self.db.collection('documentos').document(documento.id).set(data)

    # Métodos para frequência
    def get_frequencias(self) -> List[Frequencia]:
        """Obtém todas as frequências"""
        frequencias = []
        for doc in self.db.collection('frequencias').stream():
            data = doc.to_dict()
            frequencias.append(Frequencia(**data))
        return frequencias

    def salvar_frequencia(self, frequencia: Frequencia):
        """Salva uma frequência"""
        self.db.collection('frequencias').document(frequencia.id).set(asdict(frequencia))

    # Métodos para livros
    def get_livros(self) -> Dict[str, Livro]:
        """Obtém todos os livros"""
        livros = {}
        for doc in self.db.collection('livros').stream():
            data = doc.to_dict()
            livros[doc.id] = Livro(**data)
        return livros

    def salvar_livro(self, livro: Livro):
        """Salva um livro"""
        self.db.collection('livros').document(livro.codigo).set(asdict(livro))

    # Métodos para transporte
    def get_transportes(self) -> List[Transporte]:
        """Obtém todos os transportes"""
        transportes = []
        for doc in self.db.collection('transportes').stream():
            data = doc.to_dict()
            transportes.append(Transporte(**data))
        return transportes

    def salvar_transporte(self, transporte: Transporte):
        """Salva um transporte"""
        self.db.collection('transportes').document(transporte.id).set(asdict(transporte))

# ==================== CLASSES DE GESTÃO DA DIRETORIA ====================

@dataclass
class RegistroPonto:
    """Registro de ponto de funcionários e professores"""
    id: str
    registro_funcionario: str
    nome: str
    tipo: str  # Professor/Funcionário
    data: str
    hora_entrada: str
    hora_saida: str = ""
    hora_intervalo_inicio: str = ""
    hora_intervalo_fim: str = ""
    horas_trabalhadas: float = 0.0
    justificativa: str = ""
    status: str = "Normal"  # Normal/Atraso/Falta/Abonado/Atestado
    observacoes: str = ""
    
    def __post_init__(self):
        if not self.id:
            self.id = str(uuid.uuid4())[:8]
        self.calcular_horas()
    
    def calcular_horas(self):
        """Calcula total de horas trabalhadas"""
        if self.hora_entrada and self.hora_saida:
            try:
                entrada = datetime.datetime.strptime(self.hora_entrada, "%H:%M")
                saida = datetime.datetime.strptime(self.hora_saida, "%H:%M")
                diff = saida - entrada
                self.horas_trabalhadas = diff.total_seconds() / 3600
                
                # Descontar intervalo se houver
                if self.hora_intervalo_inicio and self.hora_intervalo_fim:
                    intervalo_inicio = datetime.datetime.strptime(self.hora_intervalo_inicio, "%H:%M")
                    intervalo_fim = datetime.datetime.strptime(self.hora_intervalo_fim, "%H:%M")
                    intervalo = intervalo_fim - intervalo_inicio
                    self.horas_trabalhadas -= intervalo.total_seconds() / 3600
            except:
                self.horas_trabalhadas = 0.0

@dataclass
class Ata:
    """Classe para representar atas"""
    id: str
    numero: str
    tipo: str  # Reunião/Conselho/Pedagógica/APMF/Extraordinária
    data: str
    hora_inicio: str
    hora_fim: str
    local: str
    presidente: str
    secretario: str
    participantes: List[str]
    pauta: List[str]
    discussao: str
    deliberacoes: List[str]
    encaminhamentos: List[str]
    anexos: List[str] = field(default_factory=list)
    status: str = "Rascunho"  # Rascunho/Finalizada/Aprovada
    
    def __post_init__(self):
        if not self.id:
            self.id = str(uuid.uuid4())[:8]
        if not self.numero:
            self.numero = f"ATA-{datetime.datetime.now().strftime('%Y%m')}-{random.randint(100, 999)}"

@dataclass
class NotaFiscal:
    """Classe para controle de notas fiscais"""
    id: str
    numero_nf: str
    serie: str
    fornecedor: str
    cnpj_fornecedor: str
    data_emissao: str
    data_entrada: str
    valor_total: float
    descricao: str
    categoria: str  # Material Escolar/Limpeza/Alimentação/Manutenção/Outros
    forma_pagamento: str
    parcelas: int = 1
    status_pagamento: str = "Pendente"  # Pendente/Pago/Parcial
    observacoes: str = ""
    
    def __post_init__(self):
        if not self.id:
            self.id = str(uuid.uuid4())[:8]

@dataclass
class Patrimonio:
    """Classe para controle de patrimônio"""
    id: str
    numero_tombamento: str
    descricao: str
    categoria: str  # Móvel/Equipamento/Eletrônico/Veículo/Imóvel
    marca: str
    modelo: str
    numero_serie: str
    valor_aquisicao: float
    data_aquisicao: str
    localizacao: str
    responsavel: str
    estado: str  # Novo/Bom/Regular/Ruim/Inservível
    em_uso: bool = True
    ultima_manutencao: str = ""
    proxima_manutencao: str = ""
    observacoes: str = ""
    
    def __post_init__(self):
        if not self.id:
            self.id = str(uuid.uuid4())[:8]
        if not self.numero_tombamento:
            self.numero_tombamento = f"TOMB-{datetime.datetime.now().year}-{random.randint(1000, 9999)}"

@dataclass
class ItemEstoque:
    """Classe para itens do estoque"""
    id: str
    codigo: str
    descricao: str
    categoria: str  # Material Escolar/Limpeza/Copa/Escritório/Outros
    unidade: str  # UN/CX/PCT/L/KG
    quantidade_atual: int
    quantidade_minima: int
    quantidade_maxima: int
    valor_unitario: float
    localizacao: str
    fornecedor_preferencial: str = ""
    ultima_entrada: str = ""
    ultima_saida: str = ""

    def __post_init__(self):
        if not self.id:
            self.id = str(uuid.uuid4())[:8]

# ==================== SISTEMA DE GESTÃO PARA PROFESSORES ====================

@dataclass
class TurmaInfo:
    """Informações de uma turma"""
    nome: str
    total_alunos: int
    disciplina: str = ""

class SistemaProfessor:
    """Sistema completo de gestão para Professores"""
    
    def __init__(self):
        self.turmas_info = {}  # Dict de turmas
        self.registros_presenca = []  # Lista de registros de presença
        self.notas_alunos = []  # Lista de notas lançadas
        self.planos_aula = []  # Lista de planos de aula
        self.inicializar_dados_teste()
    
    def inicializar_dados_teste(self):
        """Inicializa dados de teste para professor"""
        # Turmas de teste
        self.turmas_info = {
            'TURMA001': TurmaInfo("1º Ano A - Matemática", 25, "Matemática"),
            'TURMA002': TurmaInfo("2º Ano B - Português", 22, "Português"),
            'TURMA003': TurmaInfo("3º Ano A - História", 28, "História")
        }
        
        # Alguns registros de presença de teste
        from datetime import datetime
        hoje = datetime.now().strftime("%Y-%m-%d")
        self.registros_presenca = [
            {"turma": "TURMA001", "data": hoje, "alunos_presentes": 23, "total_alunos": 25},
            {"turma": "TURMA002", "data": hoje, "alunos_presentes": 20, "total_alunos": 22}
        ]
        
        # Notas de teste
        self.notas_alunos = [
            {"aluno": "João Silva", "turma": "TURMA001", "nota": 8.5, "disciplina": "Matemática"},
            {"aluno": "Maria Santos", "turma": "TURMA002", "nota": 9.0, "disciplina": "Português"}
        ]
        
        # Planos de aula de teste
        self.planos_aula = [
            {"turma": "TURMA001", "data": hoje, "topico": "Frações", "objetivos": "Entender frações básicas"},
            {"turma": "TURMA002", "data": hoje, "topico": "Verbos", "objetivos": "Conhecer conjugação de verbos"}
        ]
    
    def controle_presenca_completo(self):
        """Interface completa para controle de presença"""
        st.header("📊 Controle de Presença")
        st.write("Funcionalidade em desenvolvimento...")
    
    def lancamento_notas_completo(self):
        """Interface completa para lançamento de notas"""
        st.header("📝 Lançamento de Notas")
        st.write("Funcionalidade em desenvolvimento...")
    
    def planejamento_aulas_completo(self):
        """Interface completa para planejamento de aulas"""
        st.header("📚 Planejamento de Aulas")
        st.write("Funcionalidade em desenvolvimento...")
    
    def relatorios_professor_completo(self):
        """Interface completa para relatórios do professor"""
        st.header("📊 Relatórios e Estatísticas")
        st.write("Funcionalidade em desenvolvimento...")

# ==================== SISTEMA DE GESTÃO PARA ALUNOS ====================

class SistemaAluno:
    """Sistema completo para alunos e responsáveis"""

    def __init__(self):
        self.logins_alunos = {}
        self.aluno_logado = None
        self.boletins = []
        self.frequencias = []
        self.carteiras_digitais = {}
        self.comunicados = []
        self.calendario_escolar = []
        self.inicializar_dados_teste()

    def inicializar_dados_teste(self):
        """Inicializa dados de teste"""

        # Criar logins de alunos de teste
        alunos_teste = [
            {
                'rm': '2024001',
                'nome': 'João Silva Santos',
                'email': 'joao.silva@email.com',
                'email_resp': 'responsavel.joao@email.com',
                'telefone_resp': '(11) 98765-4321',
                'turma': '8A',
                'serie': '8º Ano',
                'data_nasc': '2010-03-15',
                'cpf': '123.456.789-00',
                'rg': '12.345.678-9'
            },
            {
                'rm': '2024002',
                'nome': 'Maria Oliveira Costa',
                'email': 'maria.costa@email.com',
                'email_resp': 'responsavel.maria@email.com',
                'telefone_resp': '(11) 91234-5678',
                'turma': '8A',
                'serie': '8º Ano',
                'data_nasc': '2010-07-22',
                'cpf': '987.654.321-00',
                'rg': '98.765.432-1'
            },
            {
                'rm': '2024003',
                'nome': 'Pedro Santos Lima',
                'email': 'pedro.lima@email.com',
                'email_resp': 'responsavel.pedro@email.com',
                'telefone_resp': '(11) 93456-7890',
                'turma': '9A',
                'serie': '9º Ano',
                'data_nasc': '2009-11-08',
                'cpf': '456.789.123-00',
                'rg': '45.678.912-3'
            }
        ]

        for aluno in alunos_teste:
            # Criar login (username = RM, senha padrão = RM123)
            senha_padrao = f"{aluno['rm']}123"
            senha_hash = hashlib.sha256(senha_padrao.encode()).hexdigest()

            login = LoginAluno(
                rm=aluno['rm'],
                username=aluno['rm'],
                password_hash=senha_hash,
                email=aluno['email'],
                email_responsavel=aluno['email_resp'],
                telefone_responsavel=aluno['telefone_resp'],
                data_criacao=datetime.datetime.now().strftime("%Y-%m-%d")
            )

            self.logins_alunos[aluno['rm']] = login

            # Criar carteira digital
            carteira = CarteiraEstudantil(
                rm=aluno['rm'],
                nome_aluno=aluno['nome'],
                data_nascimento=aluno['data_nasc'],
                cpf=aluno['cpf'],
                rg=aluno['rg'],
                turma=aluno['turma'],
                serie=aluno['serie'],
                turno='Manhã',
                ano_letivo=2024
            )

            self.carteiras_digitais[aluno['rm']] = carteira

            # Criar boletins de teste
            self.criar_boletins_teste(aluno)

            # Criar frequências de teste
            self.criar_frequencias_teste(aluno)

        # Criar comunicados de teste
        self.criar_comunicados_teste()

        # Criar calendário de teste
        self.criar_calendario_teste()

    def criar_boletins_teste(self, aluno):
        """Cria boletins de teste para o aluno"""
        disciplinas_notas = {
            'Português': {'notas': [8.5, 7.0, 9.0], 'faltas': 2},
            'Matemática': {'notas': [7.5, 8.0, 7.0], 'faltas': 1},
            'História': {'notas': [9.0, 8.5, 9.5], 'faltas': 0},
            'Geografia': {'notas': [8.0, 7.5, 8.5], 'faltas': 1},
            'Ciências': {'notas': [7.0, 7.5, 8.0], 'faltas': 2},
            'Inglês': {'notas': [8.5, 9.0, 8.0], 'faltas': 0},
            'Ed. Física': {'notas': [9.5, 9.0, 10.0], 'faltas': 1},
            'Artes': {'notas': [9.0, 8.5, 9.0], 'faltas': 0}
        }

        for bimestre in [1, 2, 3]:
            disciplinas_boletim = {}

            for disciplina, dados in disciplinas_notas.items():
                notas = dados['notas']
                media = sum(notas) / len(notas)
                situacao = 'APROVADO' if media >= 7.0 else 'RECUPERAÇÃO' if media >= 5.0 else 'REPROVADO'

                disciplinas_boletim[disciplina] = {
                    'notas': notas,
                    'media': round(media, 1),
                    'faltas': dados['faltas'],
                    'situacao': situacao
                }

            boletim = BoletimBimestral(
                rm_aluno=aluno['rm'],
                nome_aluno=aluno['nome'],
                turma=aluno['turma'],
                ano_letivo=2024,
                bimestre=bimestre,
                disciplinas=disciplinas_boletim,
                total_faltas=sum(d['faltas'] for d in disciplinas_boletim.values()),
                frequencia_percentual=92.5
            )

            self.boletins.append(boletim)

    def criar_frequencias_teste(self, aluno):
        """Cria registros de frequência de teste"""
        # Frequência mensal
        for mes in range(1, 4):
            detalhamento = []
            total_aulas = 80
            presencas = random.randint(70, 78)
            faltas = total_aulas - presencas
            faltas_just = random.randint(0, min(2, faltas))

            frequencia = FrequenciaAluno(
                rm_aluno=aluno['rm'],
                nome_aluno=aluno['nome'],
                turma=aluno['turma'],
                periodo='Mensal',
                data_inicio=f"2024-{mes:02d}-01",
                data_fim=f"2024-{mes:02d}-{28 if mes == 2 else 30}",
                total_aulas=total_aulas,
                presencas=presencas,
                faltas=faltas,
                faltas_justificadas=faltas_just,
                percentual_frequencia=0,
                situacao='',
                detalhamento=detalhamento
            )

            self.frequencias.append(frequencia)

    def criar_comunicados_teste(self):
        """Cria comunicados de teste"""
        comunicados = [
            {
                'titulo': 'Reunião de Pais - 1º Bimestre',
                'conteudo': 'Informamos que haverá reunião de pais no dia 15/04/2024 às 19h para entrega de boletins e discussão do desempenho dos alunos.',
                'categoria': 'Administrativo',
                'prioridade': 'Normal'
            },
            {
                'titulo': 'Aula Inaugural - Projeto Ciência na Escola',
                'conteudo': 'No próximo dia 20/04, teremos aula inaugural do projeto Ciência na Escola. Todos os alunos devem trazer material de pesquisa sobre energia renovável.',
                'categoria': 'Pedagógico',
                'prioridade': 'Alta'
            },
            {
                'titulo': 'Suspensão de Aulas - 25/04',
                'conteudo': 'Devido a manutenção elétrica na escola, as aulas do dia 25/04 estão suspensas. Os alunos terão atividades remotas.',
                'categoria': 'Administrativo',
                'prioridade': 'Urgente'
            }
        ]

        for com in comunicados:
            comunicado = Comunicado(
                id="",
                titulo=com['titulo'],
                conteudo=com['conteudo'],
                data_publicacao=datetime.datetime.now().strftime("%Y-%m-%d"),
                categoria=com['categoria'],
                prioridade=com['prioridade'],
                destinatarios=["TODOS"]
            )
            self.comunicados.append(comunicado)

    def criar_calendario_teste(self):
        """Cria calendário de teste"""
        eventos = [
            {
                'titulo': 'Dia da Família na Escola',
                'descricao': 'Evento aberto aos pais e responsáveis para conhecer as instalações e atividades escolares.',
                'data_inicio': '2024-04-10',
                'data_fim': '2024-04-10',
                'tipo': 'Evento',
                'local': 'Ginásio da Escola'
            },
            {
                'titulo': 'Prova Bimestral - Matemática',
                'descricao': 'Avaliação bimestral da disciplina de Matemática.',
                'data_inicio': '2024-04-15',
                'data_fim': '2024-04-15',
                'tipo': 'Prova',
                'local': 'Sala de Aula'
            },
            {
                'titulo': 'Férias de Meio de Ano',
                'descricao': 'Período de férias escolares.',
                'data_inicio': '2024-07-15',
                'data_fim': '2024-07-31',
                'tipo': 'Feriado',
                'local': ''
            }
        ]

        for evento in eventos:
            calendario = Calendario(
                id="",
                titulo=evento['titulo'],
                descricao=evento['descricao'],
                data_inicio=evento['data_inicio'],
                data_fim=evento['data_fim'],
                tipo=evento['tipo'],
                local=evento['local']
            )
            self.calendario_escolar.append(calendario)

    def fazer_login_aluno(self, rm: str, senha: str) -> bool:
        """Realiza login do aluno"""
        if rm in self.logins_alunos:
            login = self.logins_alunos[rm]

            if login.bloqueado:
                return False

            if login.verificar_senha(senha):
                login.registrar_acesso()
                self.aluno_logado = login
                return True
            else:
                login.tentativas_login += 1
                if login.tentativas_login >= 3:
                    login.bloqueado = True
                return False
        return False

    def logout_aluno(self):
        """Realiza logout do aluno"""
        self.aluno_logado = None

    def alterar_senha_aluno(self, senha_atual: str, nova_senha: str) -> bool:
        """Altera senha do aluno"""
        if self.aluno_logado and self.aluno_logado.verificar_senha(senha_atual):
            self.aluno_logado.atualizar_senha(nova_senha)
            return True
        return False

    def get_boletins_aluno(self, rm: str) -> List[BoletimBimestral]:
        """Obtém boletins do aluno"""
        return [b for b in self.boletins if b.rm_aluno == rm]

    def get_frequencias_aluno(self, rm: str) -> List[FrequenciaAluno]:
        """Obtém frequências do aluno"""
        return [f for f in self.frequencias if f.rm_aluno == rm]

    def get_carteira_aluno(self, rm: str) -> CarteiraEstudantil:
        """Obtém carteira digital do aluno"""
        return self.carteiras_digitais.get(rm)

    def get_comunicados_aluno(self, rm: str) -> List[Comunicado]:
        """Obtém comunicados para o aluno"""
        comunicados_aluno = []
        for c in self.comunicados:
            if "TODOS" in c.destinatarios or rm in c.destinatarios:
                comunicados_aluno.append(c)
        return comunicados_aluno

    def marcar_comunicado_lido(self, id_comunicado: str):
        """Marca comunicado como lido"""
        for c in self.comunicados:
            if c.id == id_comunicado:
                c.lido = True
                c.data_leitura = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                break

    def get_calendario_aluno(self) -> List[Calendario]:
        """Obtém calendário escolar"""
        return self.calendario_escolar

    def menu_aluno_completo(self):
        """Menu completo do aluno"""
    # ...existing code...
        st.header("🎓 Portal do Aluno")

        # Informações do aluno logado
        if self.aluno_logado:
            carteira = self.get_carteira_aluno(self.aluno_logado.rm)
            if carteira:
                col1, col2 = st.columns(2)
                with col1:
                    st.info(f"**RM:** {carteira.rm}")
                    st.info(f"**Nome:** {carteira.nome_aluno}")
                with col2:
                    st.info(f"**Turma:** {carteira.turma}")
                    st.info(f"**Série:** {carteira.serie}")

        # Menu principal
            col1, col2, col3, col4, col5 = st.columns(5)
            with col1:
                if st.button("📊 Boletim", use_container_width=True):
                    st.session_state.menu_aluno = "boletim"
            with col2:
                if st.button("📅 Frequência", use_container_width=True):
                    st.session_state.menu_aluno = "frequencia"
            with col3:
                if st.button("🆔 Carteira Digital", use_container_width=True):
                    st.session_state.menu_aluno = "carteira"
            with col4:
                if st.button("💬 Comunicados", use_container_width=True):
                    st.session_state.menu_aluno = "comunicados"
            with col5:
                if st.button("📆 Calendário", use_container_width=True):
                    st.session_state.menu_aluno = "calendario"

            col1, col2, col3, col4, col5 = st.columns(5)
            with col1:
                if st.button("⚙️ Configurações", use_container_width=True):
                    st.session_state.menu_aluno = "configuracoes"
            with col2:
                if st.button("📞 Contato Professor", use_container_width=True):
                    st.session_state.menu_aluno = "contato_professor"
            with col3:
                if st.button("📚 Material de Apoio", use_container_width=True):
                    st.session_state.menu_aluno = "material_apoio"
            with col4:
                if st.button("🏆 Méritos", use_container_width=True):
                    st.session_state.menu_aluno = "meritos"
            with col5:
                if st.button("🔙 Logout", use_container_width=True):
                    self.logout_aluno()
                    return

            # Área principal
            if 'menu_aluno' not in st.session_state:
                st.session_state.menu_aluno = "dashboard"

            if st.session_state.menu_aluno == "dashboard":
                self.dashboard_aluno()
            elif st.session_state.menu_aluno == "boletim":
                self.visualizar_boletim()
            elif st.session_state.menu_aluno == "frequencia":
                self.visualizar_frequencia()
            elif st.session_state.menu_aluno == "carteira":
                self.visualizar_carteira()
            elif st.session_state.menu_aluno == "comunicados":
                self.visualizar_comunicados()
            elif st.session_state.menu_aluno == "calendario":
                self.visualizar_calendario()
            elif st.session_state.menu_aluno == "configuracoes":
                self.configuracoes_aluno()
            elif st.session_state.menu_aluno == "contato_professor":
                self.contato_professor()
            elif st.session_state.menu_aluno == "material_apoio":
                self.material_apoio()
            elif st.session_state.menu_aluno == "meritos":
                self.meritos_aluno()

    def dashboard_aluno(self):
        """Dashboard do aluno"""
        st.subheader("📊 Meu Painel")

        if not self.aluno_logado:
            st.error("Aluno não logado!")
            return

        rm = self.aluno_logado.rm

        # Métricas principais
        col1, col2, col3, col4 = st.columns(4)

        # Boletim mais recente
        boletins = self.get_boletins_aluno(rm)
        if boletins:
            boletim_recente = max(boletins, key=lambda x: x.bimestre)
            with col1:
                st.metric("Média Geral", f"{boletim_recente.media_geral:.1f}")
        else:
            with col1:
                st.metric("Média Geral", "N/A")

        # Frequência mais recente
        frequencias = self.get_frequencias_aluno(rm)
        if frequencias:
            freq_recente = max(frequencias, key=lambda x: x.data_fim)
            with col2:
                st.metric("Frequência", f"{freq_recente.percentual_frequencia:.1f}%")
        else:
            with col2:
                st.metric("Frequência", "N/A")

        # Comunicados não lidos
        comunicados = self.get_comunicados_aluno(rm)
        nao_lidos = len([c for c in comunicados if not c.lido])
        with col3:
            st.metric("Comunicados Novos", nao_lidos)

        # Eventos próximos
        hoje = datetime.datetime.now().strftime("%Y-%m-%d")
        eventos_proximos = len([e for e in self.calendario_escolar if e.data_inicio >= hoje])
        with col4:
            st.metric("Eventos Próximos", eventos_proximos)

        # Avisos importantes
        st.markdown("---")
        st.subheader("🚨 Avisos Importantes")

        # Verificar se há comunicados urgentes não lidos
        comunicados_urgentes = [c for c in comunicados if c.prioridade == "Urgente" and not c.lido]
        if comunicados_urgentes:
            for c in comunicados_urgentes[:3]:  # Máximo 3 avisos
                st.warning(f"**{c.titulo}** - {c.data_publicacao}")

        # Verificar frequência baixa
        if frequencias and freq_recente.percentual_frequencia < 75:
            st.warning("⚠️ Sua frequência está abaixo de 75%. Entre em contato com a coordenação.")

        # Verificar recuperação
        if boletins and boletim_recente.situacao_geral == "RECUPERAÇÃO":
            st.warning("📚 Você está em regime de recuperação. Consulte seu boletim para detalhes.")

        # Próximos eventos
        st.markdown("---")
        st.subheader("📅 Próximos Eventos")

        eventos_ordenados = sorted(self.calendario_escolar, key=lambda x: x.data_inicio)
        eventos_proximos = [e for e in eventos_ordenados if e.data_inicio >= hoje][:5]

        if eventos_proximos:
            for evento in eventos_proximos:
                st.write(f"• **{evento.titulo}** - {evento.data_inicio} ({evento.tipo})")
        else:
            st.info("Nenhum evento próximo agendado.")

    def visualizar_boletim(self):
        """Visualiza boletim do aluno"""
        st.subheader("📊 Meu Boletim")

        if not self.aluno_logado:
            st.error("Aluno não logado!")
            return

        rm = self.aluno_logado.rm
        boletins = self.get_boletins_aluno(rm)

        if not boletins:
            st.info("Nenhum boletim disponível.")
            return

        # Selecionar bimestre
        bimestres = sorted(set(b.bimestre for b in boletins))
        bimestre_selecionado = st.selectbox("Selecione o Bimestre", bimestres)

        boletim = next((b for b in boletins if b.bimestre == bimestre_selecionado), None)

        if boletim:
            # Cabeçalho
            st.success(f"Boletim do {bimestre_selecionado}º Bimestre - {boletim.ano_letivo}")
            st.info(f"**Situação Geral:** {boletim.situacao_geral}")

            # Métricas
            col1, col2, col3 = st.columns(3)
            with col1:
                st.metric("Média Geral", f"{boletim.media_geral:.1f}")
            with col2:
                st.metric("Total de Faltas", boletim.total_faltas)
            with col3:
                st.metric("Frequência", f"{boletim.frequencia_percentual:.1f}%")

            # Tabela de disciplinas
            st.markdown("### 📚 Disciplinas")

            data_disciplinas = []
            for disciplina, dados in boletim.disciplinas.items():
                data_disciplinas.append({
                    'Disciplina': disciplina,
                    'Notas': ', '.join([str(n) for n in dados['notas']]),
                    'Média': dados['media'],
                    'Faltas': dados['faltas'],
                    'Situação': dados['situacao']
                })

            df = pd.DataFrame(data_disciplinas)
            st.dataframe(df, use_container_width=True)

            # Observações
            if boletim.observacoes:
                st.markdown("### 📝 Observações")
                st.info(boletim.observacoes)

    def visualizar_frequencia(self):
        """Visualiza frequência do aluno"""
        st.subheader("📅 Minha Frequência")

        if not self.aluno_logado:
            st.error("Aluno não logado!")
            return

        rm = self.aluno_logado.rm
        frequencias = self.get_frequencias_aluno(rm)

        if not frequencias:
            st.info("Nenhum registro de frequência disponível.")
            return

        # Estatísticas gerais
        total_aulas = sum(f.total_aulas for f in frequencias)
        total_presencas = sum(f.presencas for f in frequencias)
        total_faltas = sum(f.faltas for f in frequencias)
        freq_geral = (total_presencas / total_aulas * 100) if total_aulas > 0 else 0

        col1, col2, col3, col4 = st.columns(4)
        with col1:
            st.metric("Total de Aulas", total_aulas)
        with col2:
            st.metric("Total de Presenças", total_presencas)
        with col3:
            st.metric("Total de Faltas", total_faltas)
        with col4:
            st.metric("Frequência Geral", f"{freq_geral:.1f}%")

        # Tabela detalhada
        st.markdown("### 📋 Detalhamento por Período")

        data_frequencia = []
        for f in sorted(frequencias, key=lambda x: x.data_inicio, reverse=True):
            data_frequencia.append({
                'Período': f.periodo,
                'Data Início': f.data_inicio,
                'Data Fim': f.data_fim,
                'Aulas': f.total_aulas,
                'Presenças': f.presencas,
                'Faltas': f.faltas,
                'Justificadas': f.faltas_justificadas,
                'Frequência': f.situacao
            })

        df = pd.DataFrame(data_frequencia)
        st.dataframe(df, use_container_width=True)

    def visualizar_carteira(self):
        """Visualiza carteira digital do aluno"""
        st.subheader("🆔 Carteira Digital do Estudante")

        if not self.aluno_logado:
            st.error("Aluno não logado!")
            return

        rm = self.aluno_logado.rm
        carteira = self.get_carteira_aluno(rm)

        if not carteira:
            st.error("Carteira digital não encontrada!")
            return

        # Layout da carteira
        col1, col2 = st.columns([1, 2])

        with col1:
            st.markdown("### 📷 Foto")
            if carteira.foto_base64:
                st.image(carteira.foto_base64, width=150)
            else:
                st.info("Foto não disponível")

        with col2:
            st.markdown("### 📋 Dados do Aluno")
            st.write(f"**RM:** {carteira.rm}")
            st.write(f"**Nome:** {carteira.nome_aluno}")
            st.write(f"**Data de Nascimento:** {carteira.data_nascimento}")
            st.write(f"**CPF:** {carteira.cpf}")
            st.write(f"**RG:** {carteira.rg}")

            st.markdown("### 🏫 Dados Escolares")
            st.write(f"**Turma:** {carteira.turma}")
            st.write(f"**Série:** {carteira.serie}")
            st.write(f"**Turno:** {carteira.turno}")
            st.write(f"**Ano Letivo:** {carteira.ano_letivo}")

            st.markdown("### 📅 Validade")
            st.write(f"**Emissão:** {carteira.data_emissao}")
            st.write(f"**Validade:** {carteira.data_validade}")
            st.write(f"**Número:** {carteira.numero_carteira}")

        # QR Code
        st.markdown("### 📱 QR Code")
        if carteira.qr_code_base64:
            st.code(carteira.qr_code_base64, language="text")
            st.info("Este QR Code contém suas informações e pode ser usado para validação digital.")
        else:
            st.info("QR Code não disponível")

        # Opção de download (simulado)
        if st.button("📥 Baixar Carteira (PDF)"):
            st.info("Funcionalidade de download será implementada em produção.")

    def visualizar_comunicados(self):
        """Visualiza comunicados do aluno"""
        st.subheader("💬 Comunicados")

        if not self.aluno_logado:
            st.error("Aluno não logado!")
            return

        rm = self.aluno_logado.rm
        comunicados = self.get_comunicados_aluno(rm)

        if not comunicados:
            st.info("Nenhum comunicado disponível.")
            return

        # Filtros
        categorias = list(set(c.categoria for c in comunicados))
        categoria_filtro = st.selectbox("Filtrar por categoria", ["Todas"] + categorias)

        prioridades = list(set(c.prioridade for c in comunicados))
        prioridade_filtro = st.selectbox("Filtrar por prioridade", ["Todas"] + prioridades)

        # Aplicar filtros
        comunicados_filtrados = comunicados
        if categoria_filtro != "Todas":
            comunicados_filtrados = [c for c in comunicados_filtrados if c.categoria == categoria_filtro]
        if prioridade_filtro != "Todas":
            comunicados_filtrados = [c for c in comunicados_filtrados if c.prioridade == prioridade_filtro]

        # Estatísticas
        total = len(comunicados_filtrados)
        nao_lidos = len([c for c in comunicados_filtrados if not c.lido])

        col1, col2 = st.columns(2)
        with col1:
            st.metric("Total de Comunicados", total)
        with col2:
            st.metric("Não Lidos", nao_lidos)

        # Listar comunicados
        for comunicado in sorted(comunicados_filtrados, key=lambda x: x.data_publicacao, reverse=True):
            # Definir cor baseada na prioridade
            if comunicado.prioridade == "Urgente":
                cor = "🔴"
            elif comunicado.prioridade == "Alta":
                cor = "🟠"
            else:
                cor = "🔵"

            # Status de leitura
            status = "🆕" if not comunicado.lido else "✓"

            with st.expander(f"{cor} {status} {comunicado.titulo} - {comunicado.data_publicacao}"):
                st.write(f"**Categoria:** {comunicado.categoria}")
                st.write(f"**Prioridade:** {comunicado.prioridade}")
                st.write("**Conteúdo:**")
                st.info(comunicado.conteudo)

                if not comunicado.lido:
                    if st.button(f"Marcar como lido #{comunicado.id}", key=f"lido_{comunicado.id}"):
                        self.marcar_comunicado_lido(comunicado.id)
                        st.success("Comunicado marcado como lido!")
                        st.rerun()

    def visualizar_calendario(self):
        """Visualiza calendário escolar"""
        st.subheader("📆 Calendário Escolar")

        calendario = self.get_calendario_aluno()

        if not calendario:
            st.info("Nenhum evento no calendário.")
            return

        # Filtros
        tipos = list(set(c.tipo for c in calendario))
        tipo_filtro = st.selectbox("Filtrar por tipo", ["Todos"] + tipos)

        # Aplicar filtro
        eventos_filtrados = calendario
        if tipo_filtro != "Todos":
            eventos_filtrados = [c for c in eventos_filtrados if c.tipo == tipo_filtro]

        # Agrupar por mês
        eventos_por_mes = {}
        for evento in eventos_filtrados:
            mes = evento.data_inicio[:7]  # YYYY-MM
            if mes not in eventos_por_mes:
                eventos_por_mes[mes] = []
            eventos_por_mes[mes].append(evento)

        # Mostrar eventos
        for mes in sorted(eventos_por_mes.keys(), reverse=True):
            st.markdown(f"### 📅 {mes}")

            for evento in sorted(eventos_por_mes[mes], key=lambda x: x.data_inicio):
                # Ícone baseado no tipo
                if evento.tipo == "Prova":
                    icone = "📝"
                elif evento.tipo == "Feriado":
                    icone = "🏖️"
                elif evento.tipo == "Evento":
                    icone = "🎉"
                else:
                    icone = "📅"

                with st.expander(f"{icone} {evento.titulo} - {evento.data_inicio}"):
                    st.write(f"**Tipo:** {evento.tipo}")
                    if evento.local:
                        st.write(f"**Local:** {evento.local}")
                    st.write("**Descrição:**")
                    st.info(evento.descricao)
                    if evento.observacoes:
                        st.write("**Observações:**")
                        st.warning(evento.observacoes)

    def configuracoes_aluno(self):
        """Configurações do aluno"""
        st.subheader("⚙️ Configurações da Conta")

        if not self.aluno_logado:
            st.error("Aluno não logado!")
            return

        tab1, tab2, tab3 = st.tabs(["🔒 Alterar Senha", "📧 Contatos", "🔔 Notificações"])

        with tab1:
            st.markdown("### Alterar Senha")

            with st.form("alterar_senha_form"):
                senha_atual = st.text_input("Senha Atual", type="password")
                nova_senha = st.text_input("Nova Senha", type="password")
                confirmar_senha = st.text_input("Confirmar Nova Senha", type="password")

                submitted = st.form_submit_button("Alterar Senha")

                if submitted:
                    if nova_senha != confirmar_senha:
                        st.error("As senhas não coincidem!")
                    elif len(nova_senha) < 6:
                        st.error("A senha deve ter pelo menos 6 caracteres!")
                    elif self.alterar_senha_aluno(senha_atual, nova_senha):
                        st.success("Senha alterada com sucesso!")
                    else:
                        st.error("Senha atual incorreta!")

        with tab2:
            st.markdown("### Contatos de Emergência")

            login = self.aluno_logado
            st.write(f"**Email do Aluno:** {login.email}")
            st.write(f"**Email do Responsável:** {login.email_responsavel}")
            st.write(f"**Telefone do Responsável:** {login.telefone_responsavel}")

            st.info("Para alterar contatos, entre em contato com a secretaria.")

        with tab3:
            st.markdown("### Preferências de Notificação")

            st.checkbox("Receber notificações por email", value=True)
            st.checkbox("Receber lembretes de provas", value=True)
            st.checkbox("Receber comunicados urgentes", value=True)

            if st.button("Salvar Preferências"):
                st.success("Preferências salvas!")

    def contato_professor(self):
        """Contato com professores"""
        st.subheader("📞 Contato com Professores")

        st.info("Funcionalidade em desenvolvimento - em produção permitirá contato direto com professores.")

        # Professores de exemplo
        professores = [
            {"nome": "Prof. Ana Paula", "disciplina": "Matemática", "email": "ana.paula@escola.com"},
            {"nome": "Prof. Carlos Alberto", "disciplina": "Português", "email": "carlos.alberto@escola.com"},
            {"nome": "Prof. Luciana Ferreira", "disciplina": "História", "email": "luciana.ferreira@escola.com"}
        ]

        for prof in professores:
            with st.expander(f"👨‍🏫 {prof['nome']} - {prof['disciplina']}"):
                st.write(f"**Email:** {prof['email']}")
                st.write("**Horário de Atendimento:** Seg-Sex, 14h-16h")

    def material_apoio(self):
        """Material de apoio ao aluno"""
        st.subheader("📚 Material de Apoio")

        st.info("Funcionalidade em desenvolvimento - em produção terá materiais didáticos e exercícios extras.")

        materiais = [
            {"titulo": "Guia de Estudos - Matemática", "tipo": "PDF", "tamanho": "2.5 MB"},
            {"titulo": "Exercícios de Português", "tipo": "PDF", "tamanho": "1.8 MB"},
            {"titulo": "Mapa Mental - História do Brasil", "tipo": "Imagem", "tamanho": "850 KB"}
        ]

        for material in materiais:
            col1, col2, col3 = st.columns([3, 1, 1])
            with col1:
                st.write(f"📄 {material['titulo']}")
            with col2:
                st.write(f"**{material['tipo']}**")
            with col3:
                if st.button(f"📥 Baixar ({material['tamanho']})", key=f"download_{material['titulo']}"):
                    st.info("Download será implementado em produção.")

    def meritos_aluno(self):
        """Sistema de méritos do aluno"""
        st.subheader("🏆 Meus Méritos")

        st.info("Funcionalidade em desenvolvimento - em produção mostrará conquistas e certificados.")

        # Méritos de exemplo
        meritos = [
            {"titulo": "Melhor Aluno em Matemática", "data": "2024-03-15", "tipo": "Acadêmico"},
            {"titulo": "Participação no Projeto Ciência", "data": "2024-02-20", "tipo": "Extracurricular"},
            {"titulo": "100% de Frequência", "data": "2024-01-31", "tipo": "Disciplinar"}
        ]

        for merito in meritos:
            with st.expander(f"🏅 {merito['titulo']}"):
                st.write(f"**Data:** {merito['data']}")
                st.write(f"**Tipo:** {merito['tipo']}")
                st.write("**Descrição:** Conquista importante no desempenho escolar.")

# ==================== SISTEMA DE GESTÃO PARA FUNCIONÁRIOS ====================

class SistemaFuncionario:
    """Sistema completo para funcionários operacionais"""

    def __init__(self):
        self.usos_materiais = []
        self.solicitacoes_materiais = []
        self.transportes_alunos = []
        self.rotas_transporte = []
        self.chamadas_series = []
        self.consumos_materiais = []
        self.inicializar_dados_teste()

    def inicializar_dados_teste(self):
        """Inicializa dados de teste para funcionários"""
        # Itens de estoque para teste
        self.itens_estoque = {
            "PAP001": {"nome": "Papel A4", "categoria": "Material Escolar", "quantidade": 50, "unidade": "PCT"},
            "CAN001": {"nome": "Caneta Azul", "categoria": "Material Escolar", "quantidade": 30, "unidade": "CX"},
            "DET001": {"nome": "Detergente", "categoria": "Limpeza", "quantidade": 20, "unidade": "L"},
            "ALC001": {"nome": "Álcool 70%", "categoria": "Limpeza", "quantidade": 15, "unidade": "L"}
        }

        # Alunos para transporte
        self.alunos_transporte = [
            {"rm": "2024001", "nome": "João Silva", "turma": "8A", "serie": "8º Ano"},
            {"rm": "2024002", "nome": "Maria Costa", "turma": "8A", "serie": "8º Ano"},
            {"rm": "2024003", "nome": "Pedro Lima", "turma": "9A", "serie": "9º Ano"}
        ]

        # Rotas de transporte de teste
        rotas_teste = [
            RotaTransporte(
                id="",
                nome_rota="Rota Centro",
                descricao="Rota do centro da cidade para a escola",
                pontos_parada=["Praça Central", "Rua das Flores", "Escola Municipal"],
                horario_partida="06:30",
                horario_chegada="07:30",
                distancia_km=5.5,
                tempo_estimado="45 min",
                veiculo="Van Escolar 001",
                motorista="José Silva",
                telefone_motorista="(11) 98765-4321",
                capacidade_maxima=15,
                alunos_atuais=8
            ),
            RotaTransporte(
                id="",
                nome_rota="Rota Norte",
                descricao="Rota da zona norte para a escola",
                pontos_parada=["Terminal Norte", "Av. Principal", "Escola Municipal"],
                horario_partida="06:45",
                horario_chegada="07:45",
                distancia_km=7.2,
                tempo_estimado="55 min",
                veiculo="Van Escolar 002",
                motorista="Maria Santos",
                telefone_motorista="(11) 91234-5678",
                capacidade_maxima=15,
                alunos_atuais=12
            )
        ]

        for rota in rotas_teste:
            self.rotas_transporte.append(rota)

        # Transportes de alunos de teste
        transportes_teste = [
            TransporteAluno(
                id="",
                rm_aluno="2024001",
                nome_aluno="João Silva",
                turma="8A",
                serie="8º Ano",
                rota="Rota Centro",
                ponto_embarque="Praça Central",
                horario_ida="06:30",
                horario_volta="17:30",
                monitor_responsavel="Ana Paula",
                telefone_monitor="(11) 93456-7890"
            ),
            TransporteAluno(
                id="",
                rm_aluno="2024002",
                nome_aluno="Maria Costa",
                turma="8A",
                serie="8º Ano",
                rota="Rota Norte",
                ponto_embarque="Terminal Norte",
                horario_ida="06:45",
                horario_volta="17:45",
                monitor_responsavel="Carlos Alberto",
                telefone_monitor="(11) 94567-8901"
            )
        ]

        for transporte in transportes_teste:
            self.transportes_alunos.append(transporte)

    def menu_funcionario_completo(self):
        """Menu completo para funcionários"""
    # ...existing code...
        st.header("👷 Painel do Funcionário")
        col1, col2, col3, col4 = st.columns(4)
        with col1:
            if st.button("📦 Controle de Materiais", use_container_width=True):
                st.session_state.menu_funcionario = "controle_materiais"
        with col2:
            if st.button("🚐 Transporte Escolar", use_container_width=True):
                st.session_state.menu_funcionario = "transporte_escolar"
        with col3:
            if st.button("📋 Chamada de Alunos", use_container_width=True):
                st.session_state.menu_funcionario = "chamada_alunos"
        with col4:
            if st.button("📊 Relatórios", use_container_width=True):
                st.session_state.menu_funcionario = "relatorios_funcionario"

        col1, col2, col3, col4 = st.columns(4)
        with col1:
            if st.button("📝 Solicitar Material", use_container_width=True):
                st.session_state.menu_funcionario = "solicitar_material"
        with col2:
            if st.button("📈 Consumo de Materiais", use_container_width=True):
                    st.session_state.menu_funcionario = "consumo_materiais"
            with col3:
                if st.button("🔍 Consultas", use_container_width=True):
                    st.session_state.menu_funcionario = "consultas_funcionario"
            with col4:
                if st.button("🔙 Voltar", use_container_width=True):
                    return

            if 'menu_funcionario' not in st.session_state:
                st.session_state.menu_funcionario = None

            if st.session_state.menu_funcionario == "controle_materiais":
                self.controle_materiais()
            elif st.session_state.menu_funcionario == "transporte_escolar":
                self.transporte_escolar()
            elif st.session_state.menu_funcionario == "chamada_alunos":
                self.chamada_alunos()
            elif st.session_state.menu_funcionario == "relatorios_funcionario":
                self.relatorios_funcionario()
            elif st.session_state.menu_funcionario == "solicitar_material":
                self.solicitar_material()
            elif st.session_state.menu_funcionario == "consumo_materiais":
                self.consumo_materiais()
            elif st.session_state.menu_funcionario == "consultas_funcionario":
                self.consultas_funcionario()

    def controle_materiais(self):
        """Controle de materiais escolares"""
        st.subheader("📦 Controle de Materiais")

        tab1, tab2, tab3 = st.tabs(["📋 Registrar Uso", "📊 Estoque Atual", "📈 Histórico"])

        with tab1:
            self.registrar_uso_material()

        with tab2:
            self.verificar_estoque()

        with tab3:
            self.historico_materiais()

    def registrar_uso_material(self):
        """Registra uso de material por aluno"""
        st.write("### Registrar Uso de Material")

        with st.form("uso_material_form"):
            col1, col2 = st.columns(2)

            with col1:
                rm_aluno = st.selectbox("RM do Aluno", [a["rm"] for a in self.alunos_transporte])
                aluno_selecionado = next((a for a in self.alunos_transporte if a["rm"] == rm_aluno), None)
                if aluno_selecionado:
                    st.text_input("Nome", value=aluno_selecionado["nome"], disabled=True)
                    st.text_input("Turma", value=aluno_selecionado["turma"], disabled=True)

            with col2:
                material = st.selectbox("Material", list(self.itens_estoque.keys()))
                if material:
                    item = self.itens_estoque[material]
                    st.text_input("Nome do Material", value=item["nome"], disabled=True)
                    quantidade = st.number_input("Quantidade", min_value=1, max_value=item["quantidade"])

            finalidade = st.text_area("Finalidade")
            observacoes = st.text_area("Observações")

            submitted = st.form_submit_button("Registrar Uso")

            if submitted and rm_aluno and material and quantidade > 0:
                if quantidade <= self.itens_estoque[material]["quantidade"]:
                    uso = UsoMaterial(
                        id="",
                        rm_aluno=rm_aluno,
                        nome_aluno=aluno_selecionado["nome"],
                        turma=aluno_selecionado["turma"],
                        serie=aluno_selecionado["serie"],
                        material=item["nome"],
                        quantidade=quantidade,
                        data_uso=datetime.datetime.now().strftime("%Y-%m-%d"),
                        hora_uso=datetime.datetime.now().strftime("%H:%M"),
                        finalidade=finalidade,
                        responsavel_entrega="Funcionário Logado",  # Em produção, pegar do usuário logado
                        observacoes=observacoes
                    )

                    self.usos_materiais.append(uso)
                    self.itens_estoque[material]["quantidade"] -= quantidade

                    st.success(f"✅ Uso registrado com sucesso! {quantidade} {item['unidade']} de {item['nome']} utilizado(s).")
                else:
                    st.error("Quantidade insuficiente em estoque!")

    def verificar_estoque(self):
        """Verifica estoque atual de materiais"""
        st.write("### Estoque Atual")

        # Criar DataFrame para exibição
        data_estoque = []
        for codigo, item in self.itens_estoque.items():
            status = "✅ Normal" if item["quantidade"] > 10 else "⚠️ Baixo" if item["quantidade"] > 0 else "❌ Esgotado"
            data_estoque.append({
                "Código": codigo,
                "Material": item["nome"],
                "Categoria": item["categoria"],
                "Quantidade": item["quantidade"],
                "Unidade": item["unidade"],
                "Status": status
            })

        df = pd.DataFrame(data_estoque)
        st.dataframe(df, use_container_width=True)

        # Métricas
        total_itens = len(self.itens_estoque)
        itens_baixos = sum(1 for item in self.itens_estoque.values() if item["quantidade"] <= 10)
        itens_esgotados = sum(1 for item in self.itens_estoque.values() if item["quantidade"] == 0)

        col1, col2, col3, col4 = st.columns(4)
        with col1:
            st.metric("Total de Itens", total_itens)
        with col2:
            st.metric("Estoque Baixo", itens_baixos)
        with col3:
            st.metric("Esgotados", itens_esgotados)
        with col4:
            st.metric("Em Estoque", total_itens - itens_esgotados)

    def historico_materiais(self):
        """Histórico de uso de materiais"""
        st.write("### Histórico de Uso de Materiais")

        if not self.usos_materiais:
            st.info("Nenhum uso de material registrado ainda.")
            return

        # Filtros
        col1, col2, col3 = st.columns(3)
        with col1:
            filtro_data = st.date_input("Data específica", value=None)
        with col2:
            filtro_material = st.selectbox("Material", ["Todos"] + list(set(u.material for u in self.usos_materiais)))
        with col3:
            filtro_aluno = st.text_input("RM do Aluno")

        # Aplicar filtros
        usos_filtrados = self.usos_materiais

        if filtro_data:
            data_str = filtro_data.strftime("%Y-%m-%d")
            usos_filtrados = [u for u in usos_filtrados if u.data_uso == data_str]

        if filtro_material != "Todos":
            usos_filtrados = [u for u in usos_filtrados if u.material == filtro_material]

        if filtro_aluno:
            usos_filtrados = [u for u in usos_filtrados if filtro_aluno in u.rm_aluno]

        # Criar DataFrame
        data_historico = []
        for uso in sorted(usos_filtrados, key=lambda x: x.data_uso, reverse=True):
            data_historico.append({
                "Data": uso.data_uso,
                "Hora": uso.hora_uso,
                "RM": uso.rm_aluno,
                "Nome": uso.nome_aluno,
                "Turma": uso.turma,
                "Material": uso.material,
                "Quantidade": uso.quantidade,
                "Finalidade": uso.finalidade[:30] + "..." if len(uso.finalidade) > 30 else uso.finalidade
            })

        df = pd.DataFrame(data_historico)
        st.dataframe(df, use_container_width=True)

        st.info(f"Total de registros: {len(usos_filtrados)}")

    def transporte_escolar(self):
        """Gerenciamento de transporte escolar"""
        st.subheader("🚐 Transporte Escolar")

        tab1, tab2, tab3 = st.tabs(["📍 Rotas", "👥 Alunos por Rota", "📊 Monitoramento"])

        with tab1:
            self.gerenciar_rotas()

        with tab2:
            self.alunos_por_rota()

        with tab3:
            self.monitoramento_transporte()

    def gerenciar_rotas(self):
        """Gerencia rotas de transporte"""
        st.write("### Rotas de Transporte")

        for rota in self.rotas_transporte:
            with st.expander(f"🚌 {rota.nome_rota} - {rota.veiculo}"):
                col1, col2 = st.columns(2)

                with col1:
                    st.write(f"**Motorista:** {rota.motorista}")
                    st.write(f"**Telefone:** {rota.telefone_motorista}")
                    st.write(f"**Horário:** {rota.horario_partida} - {rota.horario_chegada}")
                    st.write(f"**Distância:** {rota.distancia_km} km")

                with col2:
                    st.write(f"**Capacidade:** {rota.capacidade_maxima} alunos")
                    st.write(f"**Alunos Atuais:** {rota.alunos_atuais}")
                    st.write(f"**Vagas Disponíveis:** {rota.capacidade_maxima - rota.alunos_atuais}")

                    # Status da rota
                    if rota.ativa:
                        st.success("✅ Rota Ativa")
                    else:
                        st.error("❌ Rota Inativa")

                # Pontos de parada
                st.write("**Pontos de Parada:**")
                for i, ponto in enumerate(rota.pontos_parada, 1):
                    st.write(f"  {i}. {ponto}")

    def alunos_por_rota(self):
        """Lista alunos por rota"""
        st.write("### Alunos por Rota")

        rota_selecionada = st.selectbox("Selecione a Rota", [r.nome_rota for r in self.rotas_transporte])

        if rota_selecionada:
            rota = next((r for r in self.rotas_transporte if r.nome_rota == rota_selecionada), None)
            alunos_rota = [t for t in self.transportes_alunos if t.rota == rota_selecionada]

            if alunos_rota:
                # Criar DataFrame
                data_alunos = []
                for transporte in alunos_rota:
                    data_alunos.append({
                        "RM": transporte.rm_aluno,
                        "Nome": transporte.nome_aluno,
                        "Turma": transporte.turma,
                        "Ponto de Embarque": transporte.ponto_embarque,
                        "Horário Ida": transporte.horario_ida,
                        "Horário Volta": transporte.horario_volta,
                        "Monitor": transporte.monitor_responsavel
                    })

                df = pd.DataFrame(data_alunos)
                st.dataframe(df, use_container_width=True)

                st.info(f"Total de alunos na rota: {len(alunos_rota)}")
            else:
                st.info("Nenhum aluno cadastrado nesta rota.")

    def monitoramento_transporte(self):
        """Monitoramento do transporte"""
        st.write("### Monitoramento de Transporte")

        # Métricas gerais
        total_rotas = len([r for r in self.rotas_transporte if r.ativa])
        total_alunos_transporte = len(self.transportes_alunos)
        capacidade_total = sum(r.capacidade_maxima for r in self.rotas_transporte if r.ativa)
        alunos_atuais = sum(r.alunos_atuais for r in self.rotas_transporte if r.ativa)

        col1, col2, col3, col4 = st.columns(4)
        with col1:
            st.metric("Rotas Ativas", total_rotas)
        with col2:
            st.metric("Alunos Transportados", total_alunos_transporte)
        with col3:
            st.metric("Capacidade Total", capacidade_total)
        with col4:
            st.metric("Vagas Disponíveis", capacidade_total - alunos_atuais)

        # Status das rotas
        st.write("### Status das Rotas")
        for rota in self.rotas_transporte:
            ocupacao = (rota.alunos_atuais / rota.capacidade_maxima) * 100
            status = "🟢 Baixa" if ocupacao < 60 else "🟡 Média" if ocupacao < 90 else "🔴 Alta"

            st.write(f"**{rota.nome_rota}:** {status} ({rota.alunos_atuais}/{rota.capacidade_maxima} alunos - {ocupacao:.1f}%)")

    def chamada_alunos(self):
        """Sistema de chamada de alunos"""
        st.subheader("📋 Chamada de Alunos")

        tab1, tab2 = st.tabs(["📝 Fazer Chamada", "📊 Histórico"])

        with tab1:
            self.fazer_chamada()

        with tab2:
            self.historico_chamadas()

    def fazer_chamada(self):
        """Realiza chamada de alunos"""
        st.write("### Fazer Chamada")

        with st.form("chamada_form"):
            col1, col2, col3 = st.columns(3)

            with col1:
                serie = st.selectbox("Série", ["8º Ano", "9º Ano"])
                turma = st.selectbox("Turma", ["A", "B", "C"])

            with col2:
                data = st.date_input("Data")
                horario_aula = st.time_input("Horário da Aula")

            with col3:
                disciplina = st.selectbox("Disciplina", ["Matemática", "Português", "História", "Geografia", "Ciências", "Inglês"])
                professor = st.text_input("Professor", value="Prof. Ana Paula")

            # Lista de alunos (simulada)
            alunos_turma = [
                {"rm": "2024001", "nome": "João Silva"},
                {"rm": "2024002", "nome": "Maria Costa"},
                {"rm": "2024003", "nome": "Pedro Lima"},
                {"rm": "2024004", "nome": "Ana Santos"},
                {"rm": "2024005", "nome": "Carlos Oliveira"}
            ]

            st.write("### Presença dos Alunos")
            presencas = {}
            justificadas = {}

            for aluno in alunos_turma:
                col1, col2, col3 = st.columns([2, 1, 1])
                with col1:
                    st.write(f"**{aluno['rm']} - {aluno['nome']}**")
                with col2:
                    presente = st.checkbox(f"Presente", key=f"presente_{aluno['rm']}")
                    presencas[aluno['rm']] = presente
                with col3:
                    if not presente:
                        justificada = st.checkbox(f"Justificada", key=f"justificada_{aluno['rm']}")
                        justificadas[aluno['rm']] = justificada

            observacoes = st.text_area("Observações Gerais")

            submitted = st.form_submit_button("Salvar Chamada")

            if submitted:
                # Contar presenças
                presentes = [rm for rm, presente in presencas.items() if presente]
                ausentes = [rm for rm, presente in presencas.items() if not presente]
                justificadas_lista = [rm for rm, justificada in justificadas.items() if justificada and not presencas[rm]]

                chamada = ChamadaSerie(
                    id="",
                    serie=f"{serie} - {turma}",
                    turma=turma,
                    data=data.strftime("%Y-%m-%d"),
                    horario_aula=horario_aula.strftime("%H:%M"),
                    disciplina=disciplina,
                    professor=professor,
                    presentes=presentes,
                    ausentes=ausentes,
                    justificadas=justificadas_lista,
                    total_alunos=len(alunos_turma),
                    observacoes=observacoes
                )

                self.chamadas_series.append(chamada)

                st.success("✅ Chamada salva com sucesso!")
                st.info(f"Presentes: {len(presentes)} | Ausentes: {len(ausentes)} | Justificadas: {len(justificadas_lista)}")

    def historico_chamadas(self):
        """Histórico de chamadas"""
        st.write("### Histórico de Chamadas")

        if not self.chamadas_series:
            st.info("Nenhuma chamada registrada ainda.")
            return

        # Filtros
        col1, col2, col3 = st.columns(3)
        with col1:
            filtro_data = st.date_input("Data específica", value=None)
        with col2:
            filtro_serie = st.selectbox("Série", ["Todas"] + list(set(c.serie for c in self.chamadas_series)))
        with col3:
            filtro_disciplina = st.selectbox("Disciplina", ["Todas"] + list(set(c.disciplina for c in self.chamadas_series)))

        # Aplicar filtros
        chamadas_filtradas = self.chamadas_series

        if filtro_data:
            data_str = filtro_data.strftime("%Y-%m-%d")
            chamadas_filtradas = [c for c in chamadas_filtradas if c.data == data_str]

        if filtro_serie != "Todas":
            chamadas_filtradas = [c for c in chamadas_filtradas if c.serie == filtro_serie]

        if filtro_disciplina != "Todas":
            chamadas_filtradas = [c for c in chamadas_filtradas if c.disciplina == filtro_disciplina]

        # Criar DataFrame
        data_chamadas = []
        for chamada in sorted(chamadas_filtradas, key=lambda x: x.data, reverse=True):
            frequencia = (len(chamada.presentes) / chamada.total_alunos) * 100 if chamada.total_alunos > 0 else 0
            data_chamadas.append({
                "Data": chamada.data,
                "Horário": chamada.horario_aula,
                "Série": chamada.serie,
                "Disciplina": chamada.disciplina,
                "Professor": chamada.professor,
                "Presentes": len(chamada.presentes),
                "Ausentes": len(chamada.ausentes),
                "Justificadas": len(chamada.justificadas),
                "Frequência": f"{frequencia:.1f}%"
            })

        df = pd.DataFrame(data_chamadas)
        st.dataframe(df, use_container_width=True)

        st.info(f"Total de chamadas: {len(chamadas_filtradas)}")

    def solicitar_material(self):
        """Solicita material para uso"""
        st.subheader("📝 Solicitar Material")

        with st.form("solicitacao_form"):
            col1, col2 = st.columns(2)

            with col1:
                registro_funcionario = st.text_input("Seu Registro", value="FUNC001")  # Em produção, pegar do usuário logado
                nome_funcionario = st.text_input("Seu Nome", value="João Silva")
                cargo = st.text_input("Seu Cargo", value="Zelador")

            with col2:
                material_solicitado = st.selectbox("Material Solicitado", list(self.itens_estoque.keys()))
                if material_solicitado:
                    item = self.itens_estoque[material_solicitado]
                    st.text_input("Nome do Material", value=item["nome"], disabled=True)
                    quantidade_solicitada = st.number_input("Quantidade Solicitada", min_value=1)

            justificativa = st.text_area("Justificativa da Solicitação", height=100)

            submitted = st.form_submit_button("Enviar Solicitação")

            if submitted and material_solicitado and quantidade_solicitada > 0:
                solicitacao = SolicitacaoMaterialFunc(
                    id="",
                    registro_funcionario=registro_funcionario,
                    nome_funcionario=nome_funcionario,
                    cargo=cargo,
                    material_solicitado=item["nome"],
                    quantidade_solicitada=quantidade_solicitada,
                    data_solicitacao=datetime.datetime.now().strftime("%Y-%m-%d"),
                    justificativa=justificativa
                )

                self.solicitacoes_materiais.append(solicitacao)
                st.success("✅ Solicitação enviada com sucesso!")
                st.info("A solicitação será analisada pela direção e você será notificado sobre a aprovação.")

    def consumo_materiais(self):
        """Registra consumo de materiais"""
        st.subheader("📈 Consumo de Materiais")

        tab1, tab2 = st.tabs(["➕ Registrar Consumo", "📊 Relatório"])

        with tab1:
            self.registrar_consumo()

        with tab2:
            self.relatorio_consumo()

    def registrar_consumo(self):
        """Registra consumo de material"""
        st.write("### Registrar Consumo")

        with st.form("consumo_form"):
            col1, col2 = st.columns(2)

            with col1:
                material = st.selectbox("Material", list(self.itens_estoque.keys()))
                if material:
                    item = self.itens_estoque[material]
                    st.text_input("Nome", value=item["nome"], disabled=True)
                    st.text_input("Categoria", value=item["categoria"], disabled=True)

            with col2:
                quantidade_consumida = st.number_input("Quantidade Consumida", min_value=1, max_value=item["quantidade"] if 'item' in locals() else 100)
                unidade = st.text_input("Unidade", value=item["unidade"] if 'item' in locals() else "")

            data_consumo = st.date_input("Data do Consumo")
            finalidade = st.text_area("Finalidade/Atividade")
            local_consumo = st.text_input("Local de Consumo")
            responsavel = st.text_input("Responsável", value="Funcionário Logado")  # Em produção, pegar do usuário logado
            observacoes = st.text_area("Observações")

            submitted = st.form_submit_button("Registrar Consumo")

            if submitted and material and quantidade_consumida > 0:
                consumo = ConsumoMaterial(
                    id="",
                    material=item["nome"],
                    categoria=item["categoria"],
                    quantidade_consumida=quantidade_consumida,
                    unidade=unidade,
                    data_consumo=data_consumo.strftime("%Y-%m-%d"),
                    responsavel=responsavel,
                    finalidade=finalidade,
                    local_consumo=local_consumo,
                    observacoes=observacoes
                )

                self.consumos_materiais.append(consumo)
                self.itens_estoque[material]["quantidade"] -= quantidade_consumida

                st.success(f"✅ Consumo registrado com sucesso! Estoque atualizado.")

    def relatorio_consumo(self):
        """Relatório de consumo de materiais"""
        st.write("### Relatório de Consumo")

        if not self.consumos_materiais:
            st.info("Nenhum consumo registrado ainda.")
            return

        # Filtros
        col1, col2, col3 = st.columns(3)
        with col1:
            filtro_data_inicio = st.date_input("Data Inicial")
        with col2:
            filtro_data_fim = st.date_input("Data Final")
        with col3:
            filtro_categoria = st.selectbox("Categoria", ["Todas"] + list(set(c.categoria for c in self.consumos_materiais)))

        # Aplicar filtros
        consumos_filtrados = self.consumos_materiais

        if filtro_data_inicio and filtro_data_fim:
            consumos_filtrados = [c for c in consumos_filtrados
                                if filtro_data_inicio.strftime("%Y-%m-%d") <= c.data_consumo <= filtro_data_fim.strftime("%Y-%m-%d")]

        if filtro_categoria != "Todas":
            consumos_filtrados = [c for c in consumos_filtrados if c.categoria == filtro_categoria]

        if not consumos_filtrados:
            st.warning("Nenhum consumo encontrado com os filtros aplicados.")
            return

        # Criar DataFrame
        data_consumo = []
        for consumo in sorted(consumos_filtrados, key=lambda x: x.data_consumo, reverse=True):
            data_consumo.append({
                "Data": consumo.data_consumo,
                "Material": consumo.material,
                "Categoria": consumo.categoria,
                "Quantidade": f"{consumo.quantidade_consumida} {consumo.unidade}",
                "Finalidade": consumo.finalidade[:30] + "..." if len(consumo.finalidade) > 30 else consumo.finalidade,
                "Local": consumo.local_consumo,
                "Responsável": consumo.responsavel
            })

        df = pd.DataFrame(data_consumo)
        st.dataframe(df, use_container_width=True)

        # Estatísticas
        total_consumos = len(consumos_filtrados)
        materiais_diferentes = len(set(c.material for c in consumos_filtrados))
        quantidade_total = sum(c.quantidade_consumida for c in consumos_filtrados)

        col1, col2, col3, col4 = st.columns(4)
        with col1:
            st.metric("Total de Consumos", total_consumos)
        with col2:
            st.metric("Materiais Diferentes", materiais_diferentes)
        with col3:
            st.metric("Quantidade Total", quantidade_total)
        with col4:
            st.metric("Período", f"{filtro_data_inicio.strftime('%d/%m') if filtro_data_inicio else '---'} - {filtro_data_fim.strftime('%d/%m') if filtro_data_fim else '---'}")

    def relatorios_funcionario(self):
        """Relatórios do funcionário"""
        st.subheader("📊 Relatórios")

        tab1, tab2, tab3, tab4 = st.tabs(["📦 Materiais", "🚐 Transporte", "📋 Chamadas", "📈 Consumo"])

        with tab1:
            self.relatorio_materiais_func()

        with tab2:
            self.relatorio_transporte_func()

        with tab3:
            self.relatorio_chamadas_func()

        with tab4:
            self.relatorio_consumo_func()

    def relatorio_materiais_func(self):
        """Relatório de materiais"""
        st.write("### Relatório de Materiais")

        # Métricas principais
        total_usos = len(self.usos_materiais)
        materiais_diferentes = len(set(u.material for u in self.usos_materiais))
        alunos_atendidos = len(set(u.rm_aluno for u in self.usos_materiais))
        solicitacoes_pendentes = len([s for s in self.solicitacoes_materiais if s.status == "Pendente"])

        col1, col2, col3, col4 = st.columns(4)
        with col1:
            st.metric("Usos Registrados", total_usos)
        with col2:
            st.metric("Materiais Diferentes", materiais_diferentes)
        with col3:
            st.metric("Alunos Atendidos", alunos_atendidos)
        with col4:
            st.metric("Solicitações Pendentes", solicitacoes_pendentes)

        # Status do estoque
        st.write("### Status do Estoque")
        itens_criticos = [(k, v) for k, v in self.itens_estoque.items() if v["quantidade"] <= 10]

        if itens_criticos:
            for codigo, item in itens_criticos:
                st.warning(f"⚠️ {item['nome']}: {item['quantidade']} {item['unidade']} restantes")
        else:
            st.success("✅ Todos os itens com estoque adequado")

    def relatorio_transporte_func(self):
        """Relatório de transporte"""
        st.write("### Relatório de Transporte")

        # Métricas principais
        rotas_ativas = len([r for r in self.rotas_transporte if r.ativa])
        alunos_transportados = len(self.transportes_alunos)
        capacidade_total = sum(r.capacidade_maxima for r in self.rotas_transporte if r.ativa)
        ocupacao_media = (alunos_transportados / capacidade_total * 100) if capacidade_total > 0 else 0

        col1, col2, col3, col4 = st.columns(4)
        with col1:
            st.metric("Rotas Ativas", rotas_ativas)
        with col2:
            st.metric("Alunos Transportados", alunos_transportados)
        with col3:
            st.metric("Capacidade Total", capacidade_total)
        with col4:
            st.metric("Ocupação Média", f"{ocupacao_media:.1f}%")

        # Status das rotas
        st.write("### Status das Rotas")
        for rota in self.rotas_transporte:
            if rota.ativa:
                ocupacao = (rota.alunos_atuais / rota.capacidade_maxima) * 100
                status = "🟢 Boa" if ocupacao < 80 else "🟡 Atenção" if ocupacao < 100 else "🔴 Lotada"
                st.write(f"**{rota.nome_rota}:** {status} ({rota.alunos_atuais}/{rota.capacidade_maxima})")

    def relatorio_chamadas_func(self):
        """Relatório de chamadas"""
        st.write("### Relatório de Chamadas")

        if not self.chamadas_series:
            st.info("Nenhuma chamada registrada ainda.")
            return

        # Métricas principais
        total_chamadas = len(self.chamadas_series)
        series_diferentes = len(set(c.serie for c in self.chamadas_series))
        frequencia_media = sum((len(c.presentes) / c.total_alunos * 100) for c in self.chamadas_series) / total_chamadas if total_chamadas > 0 else 0

        # Contar ausências
        total_ausencias = sum(len(c.ausentes) for c in self.chamadas_series)
        ausencias_justificadas = sum(len(c.justificadas) for c in self.chamadas_series)

        col1, col2, col3, col4 = st.columns(4)
        with col1:
            st.metric("Total de Chamadas", total_chamadas)
        with col2:
            st.metric("Séries Atendidas", series_diferentes)
        with col3:
            st.metric("Frequência Média", f"{frequencia_media:.1f}%")
        with col4:
            st.metric("Ausências Totais", total_ausencias)

        # Distribuição por série
        st.write("### Frequência por Série")
        series_freq = {}
        for chamada in self.chamadas_series:
            if chamada.serie not in series_freq:
                series_freq[chamada.serie] = []
            freq = len(chamada.presentes) / chamada.total_alunos * 100
            series_freq[chamada.serie].append(freq)

        for serie, frequencias in series_freq.items():
            media_serie = sum(frequencias) / len(frequencias)
            status = "🟢 Boa" if media_serie >= 90 else "🟡 Regular" if media_serie >= 75 else "🔴 Preocupante"
            st.write(f"**{serie}:** {status} ({media_serie:.1f}% de frequência média)")

    def relatorio_consumo_func(self):
        """Relatório de consumo"""
        st.write("### Relatório de Consumo de Materiais")

        if not self.consumos_materiais:
            st.info("Nenhum consumo registrado ainda.")
            return

        # Métricas principais
        total_consumos = len(self.consumos_materiais)
        materiais_consumidos = len(set(c.material for c in self.consumos_materiais))
        quantidade_total = sum(c.quantidade_consumida for c in self.consumos_materiais)

        # Agrupar por categoria
        consumo_por_categoria = {}
        for consumo in self.consumos_materiais:
            if consumo.categoria not in consumo_por_categoria:
                consumo_por_categoria[consumo.categoria] = 0
            consumo_por_categoria[consumo.categoria] += consumo.quantidade_consumida

        col1, col2, col3, col4 = st.columns(4)
        with col1:
            st.metric("Total de Consumos", total_consumos)
        with col2:
            st.metric("Materiais Consumidos", materiais_consumidos)
        with col3:
            st.metric("Quantidade Total", quantidade_total)
        with col4:
            st.metric("Categorias", len(consumo_por_categoria))

        # Consumo por categoria
        st.write("### Consumo por Categoria")
        for categoria, quantidade in consumo_por_categoria.items():
            st.write(f"**{categoria}:** {quantidade} unidades")

    def consultas_funcionario(self):
        """Consultas rápidas do funcionário"""
        st.subheader("🔍 Consultas Rápidas")

        tab1, tab2, tab3, tab4 = st.tabs(["👤 Alunos", "📦 Estoque", "🚐 Rotas", "📋 Solicitações"])

        with tab1:
            self.consulta_alunos()

        with tab2:
            self.consulta_estoque()

        with tab3:
            self.consulta_rotas()

        with tab4:
            self.consulta_solicitacoes()

    def consulta_alunos(self):
        """Consulta informações de alunos"""
        st.write("### Consulta de Alunos")

        busca = st.text_input("Buscar por RM ou Nome")

        if busca:
            resultados = []
            for aluno in self.alunos_transporte:
                if busca.lower() in aluno["rm"].lower() or busca.lower() in aluno["nome"].lower():
                    # Verificar transporte
                    transporte = next((t for t in self.transportes_alunos if t.rm_aluno == aluno["rm"]), None)
                    resultados.append({
                        "RM": aluno["rm"],
                        "Nome": aluno["nome"],
                        "Turma": aluno["turma"],
                        "Série": aluno["serie"],
                        "Transporte": "Sim" if transporte else "Não",
                        "Rota": transporte.rota if transporte else "-"
                    })

            if resultados:
                df = pd.DataFrame(resultados)
                st.dataframe(df, use_container_width=True)
            else:
                st.info("Nenhum aluno encontrado.")

    def consulta_estoque(self):
        """Consulta estoque de materiais"""
        st.write("### Consulta de Estoque")

        busca = st.text_input("Buscar material")

        if busca:
            resultados = []
            for codigo, item in self.itens_estoque.items():
                if busca.lower() in item["nome"].lower() or busca.lower() in item["categoria"].lower():
                    status = "✅ Normal" if item["quantidade"] > 10 else "⚠️ Baixo" if item["quantidade"] > 0 else "❌ Esgotado"
                    resultados.append({
                        "Código": codigo,
                        "Material": item["nome"],
                        "Categoria": item["categoria"],
                        "Quantidade": item["quantidade"],
                        "Unidade": item["unidade"],
                        "Status": status
                    })

            if resultados:
                df = pd.DataFrame(resultados)
                st.dataframe(df, use_container_width=True)
            else:
                st.info("Nenhum material encontrado.")

    def consulta_rotas(self):
        """Consulta rotas de transporte"""
        st.write("### Consulta de Rotas")

        rota_selecionada = st.selectbox("Selecione uma rota", ["Todas"] + [r.nome_rota for r in self.rotas_transporte])

        if rota_selecionada == "Todas":
            # Mostrar todas as rotas
            data_rotas = []
            for rota in self.rotas_transporte:
                data_rotas.append({
                    "Rota": rota.nome_rota,
                    "Veículo": rota.veiculo,
                    "Motorista": rota.motorista,
                    "Telefone": rota.telefone_motorista,
                    "Alunos": rota.alunos_atuais,
                    "Capacidade": rota.capacidade_maxima,
                    "Status": "Ativa" if rota.ativa else "Inativa"
                })

            df = pd.DataFrame(data_rotas)
            st.dataframe(df, use_container_width=True)
        else:
            # Mostrar detalhes da rota específica
            rota = next((r for r in self.rotas_transporte if r.nome_rota == rota_selecionada), None)
            if rota:
                st.write(f"**Rota:** {rota.nome_rota}")
                st.write(f"**Veículo:** {rota.veiculo}")
                st.write(f"**Motorista:** {rota.motorista} - {rota.telefone_motorista}")
                st.write(f"**Horário:** {rota.horario_partida} às {rota.horario_chegada}")
                st.write(f"**Distância:** {rota.distancia_km} km")
                st.write(f"**Ocupação:** {rota.alunos_atuais}/{rota.capacidade_maxima}")

                st.write("**Pontos de Parada:**")
                for i, ponto in enumerate(rota.pontos_parada, 1):
                    st.write(f"  {i}. {ponto}")

    def consulta_solicitacoes(self):
        """Consulta solicitações de material"""
        st.write("### Consulta de Solicitações")

        # Filtrar por status
        filtro_status = st.selectbox("Status", ["Todas", "Pendente", "Aprovado", "Rejeitado"])

        solicitacoes_filtradas = self.solicitacoes_materiais
        if filtro_status != "Todas":
            solicitacoes_filtradas = [s for s in solicitacoes_filtradas if s.status == filtro_status]

        if not solicitacoes_filtradas:
            st.info("Nenhuma solicitação encontrada.")
            return

        # Criar DataFrame
        data_solicitacoes = []
        for sol in sorted(solicitacoes_filtradas, key=lambda x: x.data_solicitacao, reverse=True):
            data_solicitacoes.append({
                "Data": sol.data_solicitacao,
                "Funcionário": sol.nome_funcionario,
                "Cargo": sol.cargo,
                "Material": sol.material_solicitado,
                "Quantidade": sol.quantidade_solicitada,
                "Status": sol.status,
                "Justificativa": sol.justificativa[:50] + "..." if len(sol.justificativa) > 50 else sol.justificativa
            })

        df = pd.DataFrame(data_solicitacoes)
        st.dataframe(df, use_container_width=True)

        st.info(f"Total de solicitações: {len(solicitacoes_filtradas)}")

# ==================== SISTEMA SUPER USUÁRIO ====================

class SistemaSuperUsuario:
    """Sistema completo para gerenciamento de super usuário"""

    def __init__(self):
        self.usuarios = {}
        self.logs_sistema = []
        self.configuracoes = {}
        self.pools_mineracao = []
        self.inicializar_dados_teste()

    def inicializar_dados_teste(self):
        """Inicializa dados de teste para super usuário"""
        # Usuários de teste
        usuarios_teste = [
            UsuarioData(
                id="",
                username="admin",
                password_hash=hashlib.sha256("admin123".encode()).hexdigest(),
                email="admin@escola.com",
                nome_completo="Administrador do Sistema",
                tipo="SUPER_USUARIO",
                permissoes=["*"]  # Todas as permissões
            ),
            UsuarioData(
                id="",
                username="secretaria01",
                password_hash=hashlib.sha256("sec123".encode()).hexdigest(),
                email="secretaria@escola.com",
                nome_completo="Maria Silva - Secretaria",
                tipo="SECRETARIA",
                permissoes=["alunos", "documentos", "relatorios"]
            ),
            UsuarioData(
                id="",
                username="diretor01",
                password_hash=hashlib.sha256("dir123".encode()).hexdigest(),
                email="diretor@escola.com",
                nome_completo="João Santos - Diretor",
                tipo="DIRETORIA",
                permissoes=["alunos", "professores", "relatorios", "financeiro"]
            ),
            UsuarioData(
                id="",
                username="prof01",
                password_hash=hashlib.sha256("prof123".encode()).hexdigest(),
                email="professor@escola.com",
                nome_completo="Ana Paula - Professora",
                tipo="PROFESSOR",
                permissoes=["boletins", "frequencia", "turmas"]
            ),
            UsuarioData(
                id="",
                username="aluno01",
                password_hash=hashlib.sha256("aluno123".encode()).hexdigest(),
                email="aluno@escola.com",
                nome_completo="Pedro Silva",
                tipo="ALUNO",
                permissoes=["boletim", "frequencia", "comunicados"]
            ),
            UsuarioData(
                id="",
                username="func01",
                password_hash=hashlib.sha256("func123".encode()).hexdigest(),
                email="funcionario@escola.com",
                nome_completo="José Lima - Zelador",
                tipo="FUNCIONARIO",
                permissoes=["material", "transporte", "chamada"]
            )
        ]

        for usuario in usuarios_teste:
            self.usuarios[usuario.username] = usuario

        # Configurações padrão do sistema
        configuracoes_teste = [
            ConfiguracaoSistema("", "nome_escola", "Escola Estadual Modelo", "Nome da instituição", "Geral", "string"),
            ConfiguracaoSistema("", "endereco_escola", "Rua Principal, 123 - Centro", "Endereço da escola", "Geral", "string"),
            ConfiguracaoSistema("", "telefone_escola", "(11) 0000-0000", "Telefone da escola", "Geral", "string"),
            ConfiguracaoSistema("", "email_escola", "contato@escola.com", "Email da escola", "Geral", "string"),
            ConfiguracaoSistema("", "ano_letivo", "2024", "Ano letivo atual", "Geral", "int"),
            ConfiguracaoSistema("", "max_tentativas_login", "3", "Máximo de tentativas de login", "Seguranca", "int"),
            ConfiguracaoSistema("", "tempo_sessao", "480", "Tempo de sessão em minutos", "Seguranca", "int"),
            ConfiguracaoSistema("", "backup_automatico", "true", "Habilitar backup automático", "Backup", "bool"),
            ConfiguracaoSistema("", "intervalo_backup", "24", "Intervalo de backup em horas", "Backup", "int"),
            ConfiguracaoSistema("", "google_sheets_enabled", "false", "Habilitar integração Google Sheets", "Integracao", "bool"),
            ConfiguracaoSistema("", "mining_enabled", "false", "Habilitar mineração", "Integracao", "bool")
        ]

        for config in configuracoes_teste:
            self.configuracoes[config.chave] = config

        # Pools de mineração de teste
        pools_teste = [
            PoolMineracao(
                id="",
                nome="Pool Principal",
                url="stratum+tcp://pool.example.com:3333",
                usuario="escola_worker",
                senha="x",
                algoritmo="SHA-256",
                moeda="BTC",
                prioridade=1
            ),
            PoolMineracao(
                id="",
                nome="Pool Backup",
                url="stratum+tcp://backup-pool.com:3333",
                usuario="escola_backup",
                senha="x",
                algoritmo="SHA-256",
                moeda="BTC",
                prioridade=2,
                ativo=False
            )
        ]

        self.pools_mineracao.extend(pools_teste)

    def estilo_botoes(self):
        """Injeta CSS para estilizar os botões"""
        st.markdown("""
            <style>
            .botao-container {
                display: flex;
                gap: 12px;
                margin: 16px 0;
                flex-wrap: wrap;
            }
            
            .btn-info .stButton > button {
                background-color: #E3F2FD !important;
                border: 1px solid #90CAF9 !important;
                border-radius: 8px !important;
                padding: 12px 16px !important;
                cursor: pointer !important;
                display: flex !important;
                align-items: center !important;
                gap: 8px !important;
                font-weight: 600 !important;
                color: #1565C0 !important;
                transition: all 0.3s ease !important;
            }
            
            .btn-success .stButton > button {
                background-color: #E8F5E9 !important;
                border: 1px solid #81C784 !important;
                color: #2E7D32 !important;
            }
            
            .btn-warning .stButton > button {
                background-color: #FFF3E0 !important;
                border: 1px solid #FFB74D !important;
                color: #E65100 !important;
            }
            
            .btn-error .stButton > button {
                background-color: #FFEBEE !important;
                border: 1px solid #EF5350 !important;
                color: #C62828 !important;
            }
            
            .btn-info .stButton > button:hover, .btn-success .stButton > button:hover, 
            .btn-warning .stButton > button:hover, .btn-error .stButton > button:hover {
                transform: translateY(-2px) !important;
                box-shadow: 0 4px 12px rgba(0,0,0,0.15) !important;
            }
            </style>
        """, unsafe_allow_html=True)

    def gerenciar_usuarios(self):
        """Menu completo de gerenciamento de usuários"""
        # Remover while True:
        st.header("👥 Gerenciamento de Usuários - Super Usuário")

        self.estilo_botoes()

        col1, col2, col3, col4, col5 = st.columns(5)
        with col1:
            st.markdown('<div class="btn-info">', unsafe_allow_html=True)
            if st.button("➕ Novo Usuário", use_container_width=True):
                st.session_state.super_menu = "novo_usuario"
            st.markdown('</div>', unsafe_allow_html=True)
        with col2:
            st.markdown('<div class="btn-success">', unsafe_allow_html=True)
            if st.button("📋 Listar Usuários", use_container_width=True):
                st.session_state.super_menu = "listar_usuarios"
            st.markdown('</div>', unsafe_allow_html=True)
        with col3:
            st.markdown('<div class="btn-warning">', unsafe_allow_html=True)
            if st.button("🔍 Buscar Usuário", use_container_width=True):
                st.session_state.super_menu = "buscar_usuario"
            st.markdown('</div>', unsafe_allow_html=True)
        with col4:
            st.markdown('<div class="btn-error">', unsafe_allow_html=True)
            if st.button("⚙️ Configurações", use_container_width=True):
                st.session_state.super_menu = "configuracoes_sistema"
            st.markdown('</div>', unsafe_allow_html=True)
        with col5:
            st.markdown('<div class="btn-info">', unsafe_allow_html=True)
            if st.button("📊 Dashboard", use_container_width=True):
                st.session_state.super_menu = "dashboard_super"
            st.markdown('</div>', unsafe_allow_html=True)

        col1, col2, col3, col4, col5 = st.columns(5)
        with col1:
            st.markdown('<div class="btn-success">', unsafe_allow_html=True)
            if st.button("📝 Logs Sistema", use_container_width=True):
                st.session_state.super_menu = "logs_sistema"
            st.markdown('</div>', unsafe_allow_html=True)
        with col2:
            st.markdown('<div class="btn-warning">', unsafe_allow_html=True)
            if st.button("📊 Relatórios", use_container_width=True):
                st.session_state.super_menu = "relatorios_super"
            st.markdown('</div>', unsafe_allow_html=True)
        with col3:
            st.markdown('<div class="btn-error">', unsafe_allow_html=True)
            if st.button("🔗 Integrações", use_container_width=True):
                st.session_state.super_menu = "integracoes"
            st.markdown('</div>', unsafe_allow_html=True)
        with col4:
            st.markdown('<div class="btn-info">', unsafe_allow_html=True)
            if st.button("⛏️ Mineração", use_container_width=True):
                st.session_state.super_menu = "mineracao"
            st.markdown('</div>', unsafe_allow_html=True)
        with col5:
            st.markdown('<div class="btn-success">', unsafe_allow_html=True)
            if st.button("🔙 Voltar", use_container_width=True):
                return
            st.markdown('</div>', unsafe_allow_html=True)

            if 'super_menu' not in st.session_state:
                st.session_state.super_menu = "dashboard_super"

            if st.session_state.super_menu == "dashboard_super":
                self.dashboard_super_usuario()
            elif st.session_state.super_menu == "novo_usuario":
                self.criar_usuario()
            elif st.session_state.super_menu == "listar_usuarios":
                self.listar_usuarios()
            elif st.session_state.super_menu == "buscar_usuario":
                self.buscar_usuario()
            elif st.session_state.super_menu == "configuracoes_sistema":
                self.configuracoes_sistema()
            elif st.session_state.super_menu == "logs_sistema":
                self.visualizar_logs()
            elif st.session_state.super_menu == "relatorios_super":
                self.relatorios_super()
            elif st.session_state.super_menu == "integracoes":
                self.gerenciar_integracoes()
            elif st.session_state.super_menu == "mineracao":
                self.gerenciar_mineracao()

    def dashboard_super_usuario(self):
        """Dashboard do super usuário"""
        st.subheader("📊 Dashboard - Super Usuário")

        # Métricas principais
        col1, col2, col3, col4 = st.columns(4)

        with col1:
            st.metric("Total de Usuários", len(self.usuarios))
        with col2:
            usuarios_ativos = sum(1 for u in self.usuarios.values() if u.ativo)
            st.metric("Usuários Ativos", usuarios_ativos)
        with col3:
            logs_hoje = len([l for l in self.logs_sistema if l.data_hora.startswith(datetime.datetime.now().strftime("%Y-%m-%d"))])
            st.metric("Logs Hoje", logs_hoje)
        with col4:
            configs_ativas = len(self.configuracoes)
            st.metric("Configurações", configs_ativas)

        # Estatísticas por tipo de usuário
        st.markdown("---")
        st.subheader("👥 Usuários por Tipo")

        tipos_usuario = {}
        for usuario in self.usuarios.values():
            tipo = usuario.tipo
            if tipo not in tipos_usuario:
                tipos_usuario[tipo] = 0
            tipos_usuario[tipo] += 1

        col1, col2, col3 = st.columns(3)
        for i, (tipo, quantidade) in enumerate(tipos_usuario.items()):
            with [col1, col2, col3][i % 3]:
                st.metric(f"Usuários {tipo}", quantidade)

        # Últimos logs do sistema
        st.markdown("---")
        st.subheader("📝 Últimas Atividades")

        logs_recentes = sorted(self.logs_sistema, key=lambda x: x.data_hora, reverse=True)[:10]

        if logs_recentes:
            for log in logs_recentes:
                st.write(f"**{log.data_hora}** - {log.usuario}: {log.acao} ({log.modulo})")
        else:
            st.info("Nenhum log registrado ainda.")

    def criar_usuario(self):
        """Cria novo usuário"""
        st.subheader("➕ Criar Novo Usuário")

        tipos_usuario = ["SUPER_USUARIO", "SECRETARIA", "DIRETORIA", "PROFESSOR", "ALUNO", "FUNCIONARIO"]

        permissoes_por_tipo = {
            "SUPER_USUARIO": ["*"],
            "SECRETARIA": ["alunos", "documentos", "relatorios"],
            "DIRETORIA": ["alunos", "professores", "relatorios", "financeiro"],
            "PROFESSOR": ["boletins", "frequencia", "turmas"],
            "ALUNO": ["boletim", "frequencia", "comunicados"],
            "FUNCIONARIO": ["material", "transporte", "chamada"]
        }

        with st.form("novo_usuario_form"):
            col1, col2 = st.columns(2)

            with col1:
                username = st.text_input("Username *")
                nome_completo = st.text_input("Nome Completo *")
                email = st.text_input("Email *")
                tipo = st.selectbox("Tipo de Usuário *", tipos_usuario)

            with col2:
                senha = st.text_input("Senha *", type="password")
                confirmar_senha = st.text_input("Confirmar Senha *", type="password")
                permissoes = st.multiselect("Permissões", permissoes_por_tipo.get(tipo, []),
                                          default=permissoes_por_tipo.get(tipo, []))

            observacoes = st.text_area("Observações")

            submitted = st.form_submit_button("Criar Usuário")

            if submitted:
                if not all([username, nome_completo, email, tipo, senha]):
                    st.error("Preencha todos os campos obrigatórios!")
                    return

                if senha != confirmar_senha:
                    st.error("As senhas não coincidem!")
                    return

                if username in self.usuarios:
                    st.error("Username já existe!")
                    return

                # Criar novo usuário
                novo_usuario = Usuario(
                    id="",
                    username=username,
                    password_hash=hashlib.sha256(senha.encode()).hexdigest(),
                    email=email,
                    nome_completo=nome_completo,
                    tipo=tipo,
                    permissoes=permissoes
                )

                self.usuarios[username] = novo_usuario

                # Registrar log
                self.registrar_log("admin", "Criar Usuário", "Usuários",
                                 f"Usuário {username} ({tipo}) criado com sucesso")

                st.success(f"✅ Usuário {username} criado com sucesso!")

    def listar_usuarios(self):
        """Lista todos os usuários"""
        st.subheader("📋 Lista de Usuários")

        if not self.usuarios:
            st.info("Nenhum usuário cadastrado.")
            return

        # Filtros
        col1, col2, col3 = st.columns(3)
        with col1:
            filtro_tipo = st.selectbox("Filtrar por tipo", ["Todos"] + list(set(u.tipo for u in self.usuarios.values())))
        with col2:
            filtro_status = st.selectbox("Filtrar por status", ["Todos", "Ativo", "Inativo"])
        with col3:
            filtro_nome = st.text_input("Buscar por nome")

        # Aplicar filtros
        usuarios_filtrados = self.usuarios.values()

        if filtro_tipo != "Todos":
            usuarios_filtrados = [u for u in usuarios_filtrados if u.tipo == filtro_tipo]

        if filtro_status != "Todos":
            ativo = filtro_status == "Ativo"
            usuarios_filtrados = [u for u in usuarios_filtrados if u.ativo == ativo]

        if filtro_nome:
            usuarios_filtrados = [u for u in usuarios_filtrados if filtro_nome.lower() in u.nome_completo.lower()]

        # Criar DataFrame
        data_usuarios = []
        for usuario in usuarios_filtrados:
            data_usuarios.append({
                'Username': usuario.username,
                'Nome': usuario.nome_completo,
                'Tipo': usuario.tipo,
                'Email': usuario.email,
                'Status': 'Ativo' if usuario.ativo else 'Inativo',
                'Último Acesso': usuario.ultimo_acesso or 'Nunca',
                'Permissões': ', '.join(usuario.permissoes)
            })

        df = pd.DataFrame(data_usuarios)
        st.dataframe(df, use_container_width=True)

        st.info(f"Total de usuários: {len(usuarios_filtrados)}")

    def buscar_usuario(self):
        """Busca usuário específico"""
        st.subheader("🔍 Buscar Usuário")

        username = st.text_input("Digite o username do usuário")

        if username and st.button("Buscar"):
            if username in self.usuarios:
                usuario = self.usuarios[username]

                st.success(f"Usuário encontrado: {usuario.nome_completo}")

                col1, col2 = st.columns(2)

                with col1:
                    st.write(f"**Username:** {usuario.username}")
                    st.write(f"**Nome:** {usuario.nome_completo}")
                    st.write(f"**Email:** {usuario.email}")
                    st.write(f"**Tipo:** {usuario.tipo}")

                with col2:
                    st.write(f"**Status:** {'Ativo' if usuario.ativo else 'Inativo'}")
                    st.write(f"**Criado em:** {usuario.data_criacao}")
                    st.write(f"**Último acesso:** {usuario.ultimo_acesso or 'Nunca'}")
                    st.write(f"**Tentativas de login:** {usuario.tentativas_login}")

                st.write("**Permissões:**")
                st.write(", ".join(usuario.permissoes))

                if usuario.observacoes:
                    st.write("**Observações:**")
                    st.info(usuario.observacoes)

                # Ações
                st.markdown("---")
                col1, col2, col3 = st.columns(3)

                with col1:
                    if st.button("Editar Usuário"):
                        st.session_state.editar_usuario = username
                        st.rerun()

                with col2:
                    novo_status = "Desativar" if usuario.ativo else "Ativar"
                    if st.button(novo_status):
                        usuario.ativo = not usuario.ativo
                        acao = "ativado" if usuario.ativo else "desativado"
                        self.registrar_log("admin", f"Usuário {acao}", "Usuários",
                                         f"Usuário {username} foi {acao}")
                        st.success(f"Usuário {acao} com sucesso!")
                        st.rerun()

                with col3:
                    if st.button("Resetar Senha", type="secondary"):
                        nova_senha = "123456"  # Senha padrão
                        usuario.atualizar_senha(nova_senha)
                        self.registrar_log("admin", "Reset Senha", "Usuários",
                                         f"Senha do usuário {username} foi resetada")
                        st.success(f"Senha resetada para: {nova_senha}")
            else:
                st.error("Usuário não encontrado!")

    def configuracoes_sistema(self):
        """Gerencia configurações do sistema"""
        st.subheader("⚙️ Configurações do Sistema")

        # Agrupar configurações por categoria
        categorias = {}
        for config in self.configuracoes.values():
            if config.categoria not in categorias:
                categorias[config.categoria] = []
            categorias[config.categoria].append(config)

        # Abas por categoria
        tabs = st.tabs(list(categorias.keys()))

        for tab, categoria in zip(tabs, categorias.keys()):
            with tab:
                st.markdown(f"### {categoria}")

                for config in categorias[categoria]:
                    col1, col2, col3 = st.columns([2, 1, 1])

                    with col1:
                        st.write(f"**{config.chave}**")
                        st.caption(config.descricao)

                    with col2:
                        if config.editavel:
                            if config.tipo == "bool":
                                novo_valor = st.checkbox("", value=config.valor.lower() == "true",
                                                       key=f"config_{config.chave}")
                                novo_valor = str(novo_valor).lower()
                            elif config.tipo == "int":
                                try:
                                    valor_int = int(config.valor)
                                except:
                                    valor_int = 0
                                novo_valor = st.number_input("", value=valor_int,
                                                           key=f"config_{config.chave}")
                                novo_valor = str(novo_valor)
                            else:
                                novo_valor = st.text_input("", value=config.valor,
                                                         key=f"config_{config.chave}")
                        else:
                            st.write(config.valor)
                            novo_valor = config.valor

                    with col3:
                        if config.editavel and st.button("💾", key=f"save_{config.chave}"):
                            if novo_valor != config.valor:
                                config.valor = novo_valor
                                config.data_modificacao = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                                config.modificado_por = "admin"
                                self.registrar_log("admin", "Alterar Configuração", "Configurações",
                                                 f"Configuração {config.chave} alterada para: {novo_valor}")
                                st.success("Configuração salva!")
                                st.rerun()

    def visualizar_logs(self):
        """Visualiza logs do sistema"""
        st.subheader("📝 Logs do Sistema")

        # Filtros
        col1, col2, col3, col4 = st.columns(4)

        with col1:
            filtro_usuario = st.selectbox("Usuário", ["Todos"] + list(set(l.usuario for l in self.logs_sistema)))

        with col2:
            filtro_modulo = st.selectbox("Módulo", ["Todos"] + list(set(l.modulo for l in self.logs_sistema)))

        with col3:
            filtro_status = st.selectbox("Status", ["Todos"] + list(set(l.status for l in self.logs_sistema)))

        with col4:
            filtro_data = st.date_input("Data específica", value=None)

        # Aplicar filtros
        logs_filtrados = self.logs_sistema

        if filtro_usuario != "Todos":
            logs_filtrados = [l for l in logs_filtrados if l.usuario == filtro_usuario]

        if filtro_modulo != "Todos":
            logs_filtrados = [l for l in logs_filtrados if l.modulo == filtro_modulo]

        if filtro_status != "Todos":
            logs_filtrados = [l for l in logs_filtrados if l.status == filtro_status]

        if filtro_data:
            data_str = filtro_data.strftime("%Y-%m-%d")
            logs_filtrados = [l for l in logs_filtrados if l.data_hora.startswith(data_str)]

        # Ordenar por data (mais recente primeiro)
        logs_filtrados.sort(key=lambda x: x.data_hora, reverse=True)

        # Mostrar logs
        if logs_filtrados:
            for log in logs_filtrados[:50]:  # Limitar a 50 registros
                # Definir cor baseada no nível
                if log.nivel == "Error":
                    cor = "🔴"
                elif log.nivel == "Warning":
                    cor = "🟠"
                else:
                    cor = "🔵"

                with st.expander(f"{cor} {log.data_hora} - {log.usuario}: {log.acao}"):
                    st.write(f"**Módulo:** {log.modulo}")
                    st.write(f"**Status:** {log.status}")
                    st.write(f"**Nível:** {log.nivel}")
                    st.write(f"**Detalhes:** {log.detalhes}")
                    if log.ip_address:
                        st.write(f"**IP:** {log.ip_address}")
        else:
            st.info("Nenhum log encontrado com os filtros aplicados.")

        st.info(f"Total de logs: {len(logs_filtrados)}")

    def relatorios_super(self):
        """Relatórios avançados do super usuário"""
        st.subheader("📊 Relatórios Avançados")

        tab1, tab2, tab3, tab4 = st.tabs(["Usuários", "Sistema", "Atividades", "Performance"])

        with tab1:
            self.relatorio_usuarios()

        with tab2:
            self.relatorio_sistema()

        with tab3:
            self.relatorio_atividades()

        with tab4:
            self.relatorio_performance()

    def relatorio_usuarios(self):
        """Relatório de usuários"""
        st.write("### 👥 Relatório de Usuários")

        # Estatísticas gerais
        total_usuarios = len(self.usuarios)
        usuarios_ativos = sum(1 for u in self.usuarios.values() if u.ativo)
        usuarios_inativos = total_usuarios - usuarios_ativos

        col1, col2, col3, col4 = st.columns(4)
        with col1:
            st.metric("Total de Usuários", total_usuarios)
        with col2:
            st.metric("Usuários Ativos", usuarios_ativos)
        with col3:
            st.metric("Usuários Inativos", usuarios_inativos)
        with col4:
            perc_ativos = (usuarios_ativos / total_usuarios * 100) if total_usuarios > 0 else 0
            st.metric("Taxa de Ativação", f"{perc_ativos:.1f}%")

        # Distribuição por tipo
        st.write("### Distribuição por Tipo de Usuário")
        tipos = {}
        for usuario in self.usuarios.values():
            tipo = usuario.tipo
            if tipo not in tipos:
                tipos[tipo] = 0
            tipos[tipo] += 1

        # Criar gráfico de barras
        fig, ax = plt.subplots()
        ax.bar(tipos.keys(), tipos.values())
        ax.set_ylabel('Quantidade')
        ax.set_title('Usuários por Tipo')
        plt.xticks(rotation=45)
        st.pyplot(fig)

    def relatorio_sistema(self):
        """Relatório do sistema"""
        st.write("### 🖥️ Relatório do Sistema")

        # Logs por período
        hoje = datetime.datetime.now()
        logs_hoje = len([l for l in self.logs_sistema if l.data_hora.startswith(hoje.strftime("%Y-%m-%d"))])
        logs_semana = len([l for l in self.logs_sistema if (hoje - datetime.datetime.strptime(l.data_hora[:10], "%Y-%m-%d")).days <= 7])
        logs_mes = len([l for l in self.logs_sistema if l.data_hora.startswith(hoje.strftime("%Y-%m"))])

        col1, col2, col3 = st.columns(3)
        with col1:
            st.metric("Logs Hoje", logs_hoje)
        with col2:
            st.metric("Logs na Semana", logs_semana)
        with col3:
            st.metric("Logs no Mês", logs_mes)

        # Status dos logs
        status_logs = {}
        for log in self.logs_sistema:
            status = log.status
            if status not in status_logs:
                status_logs[status] = 0
            status_logs[status] += 1

        st.write("### Status dos Logs")
        fig, ax = plt.subplots()
        ax.pie(status_logs.values(), labels=status_logs.keys(), autopct='%1.1f%%')
        ax.set_title('Distribuição de Status dos Logs')
        st.pyplot(fig)

    def relatorio_atividades(self):
        """Relatório de atividades"""
        st.write("### 📈 Relatório de Atividades")

        # Atividades por módulo
        modulos = {}
        for log in self.logs_sistema:
            modulo = log.modulo
            if modulo not in modulos:
                modulos[modulo] = 0
            modulos[modulo] += 1

        st.write("### Atividades por Módulo")
        fig, ax = plt.subplots()
        ax.barh(list(modulos.keys()), list(modulos.values()))
        ax.set_xlabel('Quantidade de Atividades')
        ax.set_title('Atividades por Módulo')
        st.pyplot(fig)

        # Timeline de atividades (últimos 7 dias)
        st.write("### Timeline de Atividades (Últimos 7 dias)")

        # Agrupar por dia
        dias = {}
        for i in range(7):
            dia = (hoje - datetime.timedelta(days=i)).strftime("%Y-%m-%d")
            dias[dia] = len([l for l in self.logs_sistema if l.data_hora.startswith(dia)])

        fig, ax = plt.subplots()
        ax.plot(list(dias.keys()), list(dias.values()), marker='o')
        ax.set_ylabel('Número de Atividades')
        ax.set_title('Atividades por Dia')
        plt.xticks(rotation=45)
        st.pyplot(fig)

    def relatorio_performance(self):
        """Relatório de performance"""
        st.write("### ⚡ Relatório de Performance")

        # Simulação de métricas de performance
        metricas = {
            "Tempo Médio de Resposta": "0.8s",
            "Taxa de Uptime": "99.9%",
            "Uso de CPU": "45%",
            "Uso de Memória": "2.1 GB",
            "Conexões Ativas": "127",
            "Queries por Minuto": "1,234"
        }

        col1, col2 = st.columns(2)

        with col1:
            st.write("### Métricas do Sistema")
            for metrica, valor in list(metricas.items())[:3]:
                st.metric(metrica, valor)

        with col2:
            st.write("### Recursos do Sistema")
            for metrica, valor in list(metricas.items())[3:]:
                st.metric(metrica, valor)

        # Gráfico de uso de recursos (simulado)
        st.write("### Uso de Recursos ao Longo do Tempo")

        # Dados simulados
        horas = [f"{i:02d}:00" for i in range(24)]
        cpu_usage = [random.randint(20, 80) for _ in range(24)]
        memory_usage = [random.randint(1500, 2500) for _ in range(24)]

        fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(10, 6))

        ax1.plot(horas, cpu_usage, label='CPU %', color='blue')
        ax1.set_ylabel('CPU (%)')
        ax1.set_title('Uso de CPU por Hora')
        ax1.legend()

        ax2.plot(horas, memory_usage, label='Memória (MB)', color='green')
        ax2.set_ylabel('Memória (MB)')
        ax2.set_title('Uso de Memória por Hora')
        ax2.legend()

        plt.tight_layout()
        st.pyplot(fig)

    def gerenciar_integracoes(self):
        """Gerencia integrações externas"""
        st.subheader("🔗 Integrações Externas")

        tab1, tab2, tab3 = st.tabs(["Google Sheets", "Firebase", "APIs Externas"])

        with tab1:
            self.integracao_google_sheets()

        with tab2:
            self.integracao_firebase()

        with tab3:
            self.integracao_apis()

    def integracao_google_sheets(self):
        """Integração com Google Sheets"""
        st.write("### 📊 Google Sheets Integration")

        # Verificar se está habilitado
        sheets_enabled = self.configuracoes.get("google_sheets_enabled", ConfiguracaoSistema("", "", "false", "", "", "bool")).valor.lower() == "true"

        if not sheets_enabled:
            st.warning("Integração com Google Sheets está desabilitada.")
            if st.button("Habilitar Google Sheets"):
                self.configuracoes["google_sheets_enabled"].valor = "true"
                self.registrar_log("admin", "Habilitar Integração", "Google Sheets", "Integração Google Sheets habilitada")
                st.success("Google Sheets habilitado!")
                st.rerun()
            return

        st.success("✅ Google Sheets está habilitado.")

        # Configurações da integração
        st.write("#### Configurações")

        col1, col2 = st.columns(2)

        with col1:
            spreadsheet_id = st.text_input("Spreadsheet ID", value="1ABC...XYZ")
            sheet_name = st.text_input("Nome da Planilha", value="Dados_Escola")

        with col2:
            credentials_file = st.text_input("Arquivo de Credenciais", value="credentials.json")
            auto_sync = st.checkbox("Sincronização Automática", value=True)

        if st.button("Salvar Configurações"):
            st.success("Configurações salvas!")

        # Teste de conexão
        st.write("#### Teste de Conexão")
        if st.button("Testar Conexão"):
            with st.spinner("Testando conexão..."):
                time.sleep(2)  # Simular teste
                st.success("✅ Conexão estabelecida com sucesso!")

        # Sincronização manual
        st.write("#### Sincronização de Dados")
        if st.button("Sincronizar Agora"):
            with st.spinner("Sincronizando dados..."):
                time.sleep(3)  # Simular sincronização
                self.registrar_log("admin", "Sincronização", "Google Sheets", "Dados sincronizados com Google Sheets")
                st.success("✅ Dados sincronizados com sucesso!")

    def integracao_firebase(self):
        """Integração com Firebase"""
        st.write("### 🔥 Firebase Integration")

        st.info("Firebase está configurado no modo offline para desenvolvimento.")

        # Status da conexão
        st.write("#### Status da Conexão")
        col1, col2, col3 = st.columns(3)

        with col1:
            st.metric("Status", "Offline (Desenvolvimento)")

        with col2:
            documentos_locais = 150  # Simulado
            st.metric("Documentos Locais", documentos_locais)

        with col3:
            ultima_sync = "2024-01-15 14:30"  # Simulado
            st.metric("Última Sincronização", ultima_sync)

        # Configurações
        st.write("#### Configurações do Firebase")

        firebase_config = {
            "apiKey": st.text_input("API Key", value="AIzaSy..."),
            "authDomain": st.text_input("Auth Domain", value="escola-project.firebaseapp.com"),
            "projectId": st.text_input("Project ID", value="escola-project"),
            "storageBucket": st.text_input("Storage Bucket", value="escola-project.appspot.com"),
            "databaseURL": st.text_input("Database URL", value="https://escola-project.firebaseio.com")
        }

        if st.button("Salvar Configurações Firebase"):
            st.success("Configurações do Firebase salvas!")

        # Backup e Restauração
        st.write("#### Backup e Restauração")
        col1, col2 = st.columns(2)

        with col1:
            if st.button("📤 Fazer Backup"):
                with st.spinner("Fazendo backup..."):
                    time.sleep(2)
                    self.registrar_log("admin", "Backup", "Firebase", "Backup dos dados realizado")
                    st.success("✅ Backup realizado com sucesso!")

        with col2:
            if st.button("📥 Restaurar Backup"):
                st.warning("⚠️ Esta ação irá sobrescrever os dados atuais. Tem certeza?")
                if st.button("Confirmar Restauração", type="primary"):
                    with st.spinner("Restaurando backup..."):
                        time.sleep(3)
                        self.registrar_log("admin", "Restauração", "Firebase", "Backup restaurado")
                        st.success("✅ Backup restaurado com sucesso!")

    def integracao_apis(self):
        """Integração com APIs externas"""
        st.write("### 🌐 APIs Externas")

        st.info("Configuração de integrações com APIs de terceiros.")

        # APIs disponíveis
        apis = {
            "Correios": "Rastreamento de correspondências",
            "SEED": "Sistema Educacional do Estado",
            "MEC": "Ministério da Educação",
            "IBGE": "Dados demográficos",
            "OpenWeather": "Dados meteorológicos"
        }

        for api, descricao in apis.items():
            with st.expander(f"🔌 {api} - {descricao}"):
                status = "Desabilitado"  # Simulado
                st.write(f"**Status:** {status}")

                if status == "Desabilitado":
                    if st.button(f"Habilitar {api}", key=f"enable_{api}"):
                        st.success(f"✅ {api} habilitado!")
                else:
                    col1, col2 = st.columns(2)
                    with col1:
                        if st.button(f"Configurar {api}", key=f"config_{api}"):
                            st.info("Funcionalidade de configuração em desenvolvimento.")
                    with col2:
                        if st.button(f"Testar {api}", key=f"test_{api}"):
                            with st.spinner(f"Testando {api}..."):
                                time.sleep(1)
                                st.success(f"✅ Conexão com {api} estabelecida!")

    def gerenciar_mineracao(self):
        """Gerencia pools de mineração"""
        st.subheader("⛏️ Gerenciamento de Mineração")

        # Verificar se está habilitado
        mining_enabled = self.configuracoes.get("mining_enabled", ConfiguracaoSistema("", "", "false", "", "", "bool")).valor.lower() == "true"

        if not mining_enabled:
            st.warning("Mineração está desabilitada.")
            if st.button("Habilitar Mineração"):
                self.configuracoes["mining_enabled"].valor = "true"
                self.registrar_log("admin", "Habilitar Mineração", "Sistema", "Mineração habilitada")
                st.success("Mineração habilitada!")
                st.rerun()
            return

        st.success("✅ Mineração está habilitada.")

        tab1, tab2, tab3 = st.tabs(["Pools Ativos", "Configurar Pools", "Monitoramento"])

        with tab1:
            self.pools_ativos()

        with tab2:
            self.configurar_pools()

        with tab3:
            self.monitoramento_mineracao()

    def pools_ativos(self):
        """Mostra pools de mineração ativos"""
        st.write("### 🏊 Pools de Mineração Ativos")

        pools_ativos = [p for p in self.pools_mineracao if p.ativo]

        if not pools_ativos:
            st.info("Nenhum pool ativo.")
            return

        for pool in pools_ativos:
            with st.expander(f"⛏️ {pool.nome} - {pool.moeda}"):
                col1, col2, col3 = st.columns(3)

                with col1:
                    st.write(f"**URL:** {pool.url}")
                    st.write(f"**Usuário:** {pool.usuario}")
                    st.write(f"**Algoritmo:** {pool.algoritmo}")

                with col2:
                    st.write(f"**Prioridade:** {pool.prioridade}")
                    st.write(f"**Hashrate:** {pool.hashrate_atual} MH/s")
                    st.write(f"**Blocos:** {pool.blocos_encontrados}")

                with col3:
                    st.write(f"**Última Conexão:** {pool.ultima_conexao or 'Nunca'}")
                    if st.button(f"Desativar {pool.nome}", key=f"disable_{pool.id}"):
                        pool.ativo = False
                        self.registrar_log("admin", "Desativar Pool", "Mineração", f"Pool {pool.nome} desativado")
                        st.success(f"Pool {pool.nome} desativado!")
                        st.rerun()

    def configurar_pools(self):
        """Configura pools de mineração"""
        st.write("### ⚙️ Configurar Pools de Mineração")

        # Formulário para novo pool
        with st.expander("➕ Adicionar Novo Pool"):
            with st.form("novo_pool_form"):
                col1, col2 = st.columns(2)

                with col1:
                    nome = st.text_input("Nome do Pool *")
                    url = st.text_input("URL do Pool *")
                    usuario = st.text_input("Usuário/Worker *")

                with col2:
                    senha = st.text_input("Senha")
                    algoritmo = st.selectbox("Algoritmo", ["SHA-256", "Scrypt", "Ethash", "RandomX"])
                    moeda = st.selectbox("Moeda", ["BTC", "LTC", "ETH", "XMR"])

                prioridade = st.slider("Prioridade", 1, 10, 1)
                ativo = st.checkbox("Ativo", value=True)

                submitted = st.form_submit_button("Adicionar Pool")

                if submitted:
                    if not all([nome, url, usuario]):
                        st.error("Preencha todos os campos obrigatórios!")
                        return

                    novo_pool = PoolMineracao(
                        id="",
                        nome=nome,
                        url=url,
                        usuario=usuario,
                        senha=senha,
                        algoritmo=algoritmo,
                        moeda=moeda,
                        prioridade=prioridade,
                        ativo=ativo
                    )

                    self.pools_mineracao.append(novo_pool)
                    self.registrar_log("admin", "Adicionar Pool", "Mineração", f"Pool {nome} adicionado")
                    st.success(f"✅ Pool {nome} adicionado com sucesso!")

        # Lista de pools configurados
        st.write("### 📋 Pools Configurados")

        if self.pools_mineracao:
            for pool in self.pools_mineracao:
                status = "✅ Ativo" if pool.ativo else "❌ Inativo"
                with st.expander(f"{status} {pool.nome} ({pool.moeda})"):
                    st.write(f"**URL:** {pool.url}")
                    st.write(f"**Usuário:** {pool.usuario}")
                    st.write(f"**Algoritmo:** {pool.moeda}")
                    st.write(f"**Prioridade:** {pool.prioridade}")

                    col1, col2 = st.columns(2)
                    with col1:
                        if st.button(f"Editar {pool.nome}", key=f"edit_{pool.id}"):
                            st.info("Funcionalidade de edição em desenvolvimento.")
                    with col2:
                        if st.button(f"Remover {pool.nome}", key=f"remove_{pool.id}", type="secondary"):
                            self.pools_mineracao.remove(pool)
                            self.registrar_log("admin", "Remover Pool", "Mineração", f"Pool {pool.nome} removido")
                            st.success(f"Pool {pool.nome} removido!")
                            st.rerun()
        else:
            st.info("Nenhum pool configurado.")

    def monitoramento_mineracao(self):
        """Monitoramento da mineração"""
        st.write("### 📊 Monitoramento de Mineração")

        # Métricas gerais
        total_pools = len(self.pools_mineracao)
        pools_ativos = len([p for p in self.pools_mineracao if p.ativo])
        hashrate_total = sum(p.hashrate_atual for p in self.pools_mineracao if p.ativo)
        blocos_total = sum(p.blocos_encontrados for p in self.pools_mineracao)

        col1, col2, col3, col4 = st.columns(4)

        with col1:
            st.metric("Total de Pools", total_pools)
        with col2:
            st.metric("Pools Ativos", pools_ativos)
        with col3:
            st.metric("Hashrate Total", f"{hashrate_total} MH/s")
        with col4:
            st.metric("Blocos Encontrados", blocos_total)

        # Status dos pools
        st.write("### 🔄 Status dos Pools")

        if pools_ativos > 0:
            # Simular dados de monitoramento
            dados_monitoramento = []
            for pool in [p for p in self.pools_mineracao if p.ativo]:
                dados_monitoramento.append({
                    'Pool': pool.nome,
                    'Hashrate': f"{pool.hashrate_atual} MH/s",
                    'Temperatura': f"{random.randint(50, 75)}°C",
                    'Status': 'Online' if random.random() > 0.1 else 'Offline',
                    'Última Conexão': pool.ultima_conexao or 'Agora'
                })

            df = pd.DataFrame(dados_monitoramento)
            st.dataframe(df, use_container_width=True)
        else:
            st.info("Nenhum pool ativo para monitorar.")

        # Gráfico de performance (simulado)
        st.write("### 📈 Performance ao Longo do Tempo")

        # Dados simulados
        horas = [f"{i:02d}:00" for i in range(24)]
        hashrate_historico = [hashrate_total + random.randint(-50, 50) for _ in range(24)]

        fig, ax = plt.subplots()
        ax.plot(horas, hashrate_historico, marker='o', color='orange')
        ax.set_ylabel('Hashrate (MH/s)')
        ax.set_title('Hashrate ao Longo do Dia')
        plt.xticks(rotation=45)
        st.pyplot(fig)

    def registrar_log(self, usuario: str, acao: str, modulo: str, detalhes: str,
                     status: str = "Sucesso", nivel: str = "Info"):
        """Registra uma atividade no log do sistema"""
        log = LogSistema(
            id="",
            usuario=usuario,
            acao=acao,
            modulo=modulo,
            detalhes=detalhes,
            status=status,
            nivel=nivel
        )
        self.logs_sistema.append(log)

# ==================== FUNÇÃO PRINCIPAL DO STREAMLIT ====================

def main():
    """Função principal da aplicação Streamlit"""
    st.set_page_config(
        page_title="SIGE - Sistema de Gestão Escolar",
        page_icon="🎓",
        layout="wide",
        initial_sidebar_state="expanded"
    )

    # Inicializar o sistema
    sistema = SistemaEscolar()

    # Título principal
    # ...existing code...

    # Verificar se há usuário logado na sessão
    if 'usuario_logado' not in st.session_state:
        st.session_state.usuario_logado = None
        st.session_state.sessao_ativa = False

    # Se não está logado, mostrar tela de login
    if not st.session_state.sessao_ativa:
        mostrar_tela_login(sistema)
    else:
        # Se está logado, mostrar o menu apropriado
        usuario = st.session_state.usuario_logado

        # Header com informações do usuário
        col1, col2, col3 = st.columns([2, 1, 1])
        with col1:
            st.markdown(f"**Usuário:** {usuario.nome_completo}")
            st.markdown(f"**Tipo:** {usuario.tipo}")
        with col3:
            if st.button("🚪 Logout"):
                sistema.fazer_logout()
                st.session_state.usuario_logado = None
                st.session_state.sessao_ativa = False
                st.rerun()

        st.markdown("---")

        # Mostrar menu baseado no tipo de usuário
        if usuario.tipo == 'SUPER_USUARIO':
            sistema.menu_super_usuario()
        elif usuario.tipo == 'SECRETARIA':
            sistema.menu_secretaria()
        elif usuario.tipo == 'DIRETORIA':
            sistema.menu_diretoria()
        elif usuario.tipo == 'PROFESSOR':
            sistema.menu_professor()
        elif usuario.tipo == 'ALUNO':
            sistema.menu_aluno()
        elif usuario.tipo == 'FUNCIONARIO':
            sistema.menu_funcionario()

def mostrar_tela_login(sistema):
    """Mostra a tela de login"""
    st.markdown("<h1 style='text-align: center;'>🎓 Sistema de Gestão Escolar - SIGE</h1>", unsafe_allow_html=True)
    st.markdown("<h2 style='text-align: center;'>🔐 Login no Sistema</h2>", unsafe_allow_html=True)
    st.markdown("<h3 style='text-align: center;'>📚 BEM-VINDO AO SISTEMA ESCOLAR</h3>", unsafe_allow_html=True)
    st.markdown("<p style='text-align: center;'>Por favor, realize o login para continuar.</p>", unsafe_allow_html=True)

    with st.form("login_form"):
        username = st.text_input("👤 Usuário")
        password = st.text_input("🔒 Senha", type="password")

        submitted = st.form_submit_button("🔐 Fazer Login")

        if submitted:
            if username and password:
                if sistema.fazer_login(username, password):
                    st.session_state.usuario_logado = sistema.usuario_logado
                    st.session_state.sessao_ativa = True
                    st.success("✅ Login realizado com sucesso!")
                    st.rerun()
            else:
                st.error("Preencha usuário e senha!")

    # ...existing code...

if __name__ == "__main__":
    main()