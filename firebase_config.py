import firebase_admin
from firebase_admin import credentials, db
import os

# Classe adaptadora para Realtime Database (simula API do Firestore)
class RealtimeDatabaseAdapter:
    """Adaptador que simula a API do Firestore usando Realtime Database"""

    def __init__(self, ref):
        self.ref = ref

    def collection(self, name):
        return RealtimeCollection(self.ref, name)

class RealtimeCollection:
    def __init__(self, ref, name):
        self.ref = ref
        self.name = name
        self.collection_ref = ref.child(name)

    def document(self, doc_id):
        return RealtimeDocument(self.collection_ref, doc_id)

    def stream(self):
        try:
            data = self.collection_ref.get()
            if data:
                for key, value in data.items():
                    yield RealtimeDocumentSnapshot(key, value)
        except:
            # Retorna vazio se não conseguir ler
            return

    def limit(self, n):
        # Retorna uma versão limitada (simula o comportamento do Firestore)
        return RealtimeLimitedCollection(self.collection_ref, n)

class RealtimeLimitedCollection:
    def __init__(self, collection_ref, limit):
        self.collection_ref = collection_ref
        self.limit = limit

    def stream(self):
        try:
            data = self.collection_ref.get()
            if data:
                count = 0
                for key, value in data.items():
                    if count >= self.limit:
                        break
                    yield RealtimeDocumentSnapshot(key, value)
                    count += 1
        except:
            return

class RealtimeDocument:
    def __init__(self, collection_ref, doc_id):
        self.collection_ref = collection_ref
        self.doc_id = doc_id
        self.doc_ref = collection_ref.child(doc_id)

    def get(self):
        try:
            data = self.doc_ref.get()
            return RealtimeDocumentSnapshot(self.doc_id, data)
        except:
            return RealtimeDocumentSnapshot(self.doc_id, None)

    def set(self, data):
        self.doc_ref.set(data)

    def update(self, data):
        try:
            current = self.doc_ref.get() or {}
            current.update(data)
            self.doc_ref.set(current)
        except:
            # Se não conseguir ler, apenas define
            self.doc_ref.set(data)

    def delete(self):
        self.doc_ref.delete()

class RealtimeDocumentSnapshot:
    def __init__(self, doc_id, data):
        self.id = doc_id
        self._data = data

    def exists(self):
        return self._data is not None

    def to_dict(self):
        return self._data or {}

class MockFirestoreClient:
    """Mock client para Firestore quando não há credenciais configuradas"""

    def __init__(self):
        self.data = {}  # Armazenamento em memória

    def collection(self, name):
        return MockCollection(self.data, name)

class MockCollection:
    def __init__(self, data, name):
        self.data = data
        self.name = name
        if name not in self.data:
            self.data[name] = {}

    def document(self, doc_id):
        return MockDocument(self.data[self.name], doc_id)

    def stream(self):
        for doc_id, doc_data in self.data[self.name].items():
            yield MockDocumentSnapshot(doc_id, doc_data)

    def limit(self, n):
        # Retorna uma versão limitada (simula o comportamento do Firestore)
        return MockLimitedCollection(self.data, self.name, n)

class MockLimitedCollection:
    def __init__(self, data, name, limit):
        self.data = data
        self.name = name
        self.limit = limit

    def stream(self):
        count = 0
        for doc_id, doc_data in self.data[self.name].items():
            if count >= self.limit:
                break
            yield MockDocumentSnapshot(doc_id, doc_data)
            count += 1

class MockDocument:
    def __init__(self, collection_data, doc_id):
        self.collection_data = collection_data
        self.doc_id = doc_id

    def get(self):
        if self.doc_id in self.collection_data:
            return MockDocumentSnapshot(self.doc_id, self.collection_data[self.doc_id])
        return MockDocumentSnapshot(self.doc_id, None)

    def set(self, data):
        self.collection_data[self.doc_id] = data

    def update(self, data):
        if self.doc_id in self.collection_data:
            self.collection_data[self.doc_id].update(data)
        else:
            self.collection_data[self.doc_id] = data

    def delete(self):
        if self.doc_id in self.collection_data:
            del self.collection_data[self.doc_id]

class MockDocumentSnapshot:
    def __init__(self, doc_id, data):
        self.id = doc_id
        self._data = data

    def exists(self):
        return self._data is not None

    def to_dict(self):
        return self._data

def initialize_firebase():
    """Inicializa o Firebase com as credenciais ou modo mock"""
    try:
        # Verifica se já foi inicializado
        firebase_admin.get_app()
        ref = db.reference()
        return RealtimeDatabaseAdapter(ref)
    except ValueError:
        # Se não foi inicializado, tenta inicializar
        cred_path = os.getenv('FIREBASE_CREDENTIALS_PATH', 'firebase-credentials.json')

        if os.path.exists(cred_path):
            try:
                cred = credentials.Certificate(cred_path)
                firebase_admin.initialize_app(cred, {
                    'databaseURL': 'https://banco-de-dados-ce-default-rtdb.firebaseio.com/'
                })
                ref = db.reference()
                print("✅ Firebase conectado com credenciais reais!")
                return RealtimeDatabaseAdapter(ref)
            except Exception as e:
                print(f"❌ Erro ao conectar com Firebase: {e}")
                print("🔄 Usando modo offline...")
                return MockFirestoreClient()
        else:
            # Modo desenvolvimento/offline
            print("⚠️  Firebase não configurado. Usando modo offline.")
            print("📝 Os dados serão armazenados apenas na memória da sessão.")
            print("🔧 Para persistência real, configure as credenciais do Firebase.")
            print()

            # Retorna cliente mock
            return MockFirestoreClient()