# vector_store.py - FIXED FOR ZVEC 0.6.0
import zvec
from zvec import Query  # <--- ДОБАВИТЬ ЭТО
import os
import json
import numpy as np
from pathlib import Path
from datetime import datetime
from sentence_transformers import SentenceTransformer
import shutil
import time

os.environ['HF_HUB_DISABLE_SYMLINKS_WARNING'] = '1'


class VectorStore:
    def __init__(self, db_path="./zvec_data", force_recreate=False):
        """Инициализация векторного хранилища"""
        self.db_path = db_path
        self.collection = None
        self.force_recreate = force_recreate
        self._counter_path = Path(db_path) / "relay_doc_count.json"
        self._doc_count = 0
        self._all_docs_cache = []

        print("📥 Загрузка модели эмбеддингов...")
        self.encoder = SentenceTransformer('intfloat/multilingual-e5-small')
        self.embedding_dim = 384
        self.collection_name = "relay_docs"

        Path(db_path).mkdir(parents=True, exist_ok=True)
        self._init_collection()

    def _init_collection(self):
        """Инициализация коллекции"""
        collection_path = f"{self.db_path}/{self.collection_name}"

        if self.force_recreate:
            print("🗑️ Принудительное удаление базы...")
            if Path(collection_path).exists():
                shutil.rmtree(collection_path)
            old_collection = f"{self.db_path}/relay"
            if Path(old_collection).exists():
                shutil.rmtree(old_collection)
            self._doc_count = 0
            self._save_doc_count(0)
            self._create_collection(collection_path)
            return

        if Path(collection_path).exists() and any(Path(collection_path).iterdir()):
            try:
                print("🔍 Открытие существующей коллекции...")
                self.collection = zvec.open(collection_path)
                
                if self.collection is not None:
                    print("✅ Коллекция успешно открыта")
                    self._doc_count = self._load_doc_count()
                    print(f"📊 Документов в базе: {self._doc_count}")
                    self._load_all_docs_to_cache()
                    return
            except Exception as e:
                print(f"⚠️ Ошибка открытия: {e}")
                print("🔄 Пересоздаем коллекцию...")
                shutil.rmtree(collection_path, ignore_errors=True)

        self._create_collection(collection_path)

    def _create_collection(self, collection_path):
        """Создание новой коллекции"""
        print("📦 Создание новой коллекции...")
        
        if Path(collection_path).exists():
            shutil.rmtree(collection_path)
        
        schema = zvec.CollectionSchema(
            name=self.collection_name,
            vectors=zvec.VectorSchema(
                name="embedding",
                data_type=zvec.DataType.VECTOR_FP32,
                dimension=self.embedding_dim
            ),
            fields=[
                zvec.FieldSchema(name="doc_id", data_type=zvec.DataType.STRING),
                zvec.FieldSchema(name="doc_type", data_type=zvec.DataType.STRING),
                zvec.FieldSchema(name="equipment_name", data_type=zvec.DataType.STRING),
                zvec.FieldSchema(name="protection_name", data_type=zvec.DataType.STRING),
                zvec.FieldSchema(name="file_name", data_type=zvec.DataType.STRING),
                zvec.FieldSchema(name="timestamp", data_type=zvec.DataType.STRING),
                zvec.FieldSchema(name="text", data_type=zvec.DataType.STRING),
            ]
        )

        try:
            self.collection = zvec.create_and_open(collection_path, schema)
            print("✅ Коллекция создана")
            self._doc_count = 0
            self._save_doc_count(0)
            self._all_docs_cache = []
            
        except Exception as e:
            print(f"❌ Ошибка создания коллекции: {e}")
            raise


    def _load_all_docs_to_cache(self):
        """Загрузка всех документов в кеш через один большой запрос"""
        try:
            if self.collection is None:
                return
            
            print("📚 Загрузка всех документов в кеш...")
            output_fields = ["doc_id", "doc_type", "equipment_name", 
                             "protection_name", "file_name", "timestamp", "text"]
            
            # Делаем запрос по общему вектору, чтобы вытащить максимум документов
            dummy_embedding = self.get_embedding("passage: документация рза защита трансформатор")
            
            search_query = Query(field_name="embedding", vector=dummy_embedding)
            
            # Просим выдать до 2000 документов за раз
            results = self.collection.query(
                queries=search_query,
                topk=2000, 
                output_fields=output_fields,
                include_vector=False
            )
            
            self._all_docs_cache = self._format_results(results)
            print(f"✅ Загружено {len(self._all_docs_cache)} документов в кеш")
                    
        except Exception as e:
            print(f"❌ Ошибка загрузки кеша: {e}")
            import traceback
            traceback.print_exc()




    def _vector_search(self, query_text, top_k=5):
        """Векторный поиск по официальному API zvec 0.6.0"""
        try:
            query_embedding = self.get_embedding(f"query: {query_text}")
            
            output_fields = ["doc_id", "doc_type", "equipment_name", 
                             "protection_name", "file_name", "timestamp", "text"]
            
            # Формируем запрос точно по документации zvec
            search_query = Query(
                field_name="embedding", 
                vector=query_embedding
            )
            
            results = self.collection.query(
                queries=search_query,
                topk=top_k,
                output_fields=output_fields,
                include_vector=False
            )
            
            return self._format_results(results)
            
        except Exception as e:
            print(f"  ❌ Ошибка поиска zvec: {e}")
            import traceback
            traceback.print_exc()
            return []



    def _format_results(self, results):
        """Форматирование DocList от zvec в список словарей"""
        formatted = []
        if not results:
            return formatted
            
        # results - это объект DocList, по нему можно итерироваться
        for doc in results:
            try:
                doc_id = getattr(doc, 'id', None)
                score = getattr(doc, 'score', 0.0)
                
                # Извлекаем поля. Zvec может возвращать их в doc.fields 
                # или располагать прямо как атрибуты (doc.text, doc.doc_id)
                if hasattr(doc, 'fields') and doc.fields:
                    fields = doc.fields
                elif hasattr(doc, '__dict__'):
                    # Фоллбэк: собираем все атрибуты, кроме служебных
                    fields = {k: v for k, v in doc.__dict__.items() 
                              if k not in ['id', 'score', 'vectors', 'fields']}
                else:
                    fields = {}
                    
                formatted.append({
                    'doc_id': doc_id or fields.get('doc_id'),
                    'doc_type': fields.get('doc_type', ''),
                    'equipment_name': fields.get('equipment_name', ''),
                    'protection_name': fields.get('protection_name', ''),
                    'text': fields.get('text', ''),
                    'file_name': fields.get('file_name', ''),
                    'timestamp': fields.get('timestamp', ''),
                    'score': float(score) if score is not None else 0.0,
                    'metadata': fields
                })
            except Exception as e:
                continue
                
        return formatted



    def _doc_to_dict(self, doc, score=0.0):
        """Конвертация документа zvec в словарь"""
        fields = doc.fields if hasattr(doc, 'fields') else {}
        return {
            'doc_id': doc.id,
            'doc_type': fields.get('doc_type', ''),
            'equipment_name': fields.get('equipment_name', ''),
            'protection_name': fields.get('protection_name', ''),
            'text': fields.get('text', ''),
            'file_name': fields.get('file_name', ''),
            'timestamp': fields.get('timestamp', ''),
            'score': score,  # Теперь скор корректно передается
            'metadata': fields
        }





    def _load_doc_count(self):
        if self._counter_path.exists():
            try:
                with open(self._counter_path, 'r', encoding='utf-8') as f:
                    return json.load(f).get('doc_count', 0)
            except:
                pass
        return 0

    def _save_doc_count(self, count):
        try:
            with open(self._counter_path, 'w', encoding='utf-8') as f:
                json.dump({'doc_count': count, 'updated': datetime.now().isoformat()}, f)
        except:
            pass

    def get_doc_count(self):
        return self._doc_count

    def get_embedding(self, text):
        return self.encoder.encode(text).tolist()

    def add_document(self, text, metadata):
        if self.collection is None:
            raise RuntimeError("Коллекция не инициализирована")

        embedding = self.get_embedding(f"passage: {text}")
        doc_id = metadata.get('doc_id', f"doc_{hash(text)}_{int(time.time())}")

        doc = zvec.Doc(
            id=doc_id,
            vectors={"embedding": embedding},
            fields={
                "doc_id": doc_id,
                "doc_type": metadata.get('doc_type', 'unknown'),
                "equipment_name": metadata.get('equipment_name', ''),
                "protection_name": metadata.get('protection_name', ''),
                "file_name": metadata.get('file_name', ''),
                "timestamp": metadata.get('timestamp', datetime.now().isoformat()),
                "text": text,
            }
        )

        try:
            self.collection.upsert(doc)
            self._doc_count += 1
            self._save_doc_count(self._doc_count)
            # Инвалидируем кеш при добавлении
            self._all_docs_cache = [] 
            return doc_id
        except Exception as e:
            print(f"❌ Ошибка добавления: {e}")
            return None

    def search(self, query, top_k=5):
        """Универсальный поиск"""
        if self.collection is None:
            print("❌ Коллекция не инициализирована")
            return []

        try:
            print(f"🔍 Поиск: '{query[:50]}...'")
            
            # Сначала пробуем векторный поиск
            results = self._vector_search(query, top_k)
            if results:
                return results
            
            # Fallback на кеш
            print("⚠️ Векторный поиск не дал результатов, используем кеш...")
            return self._search_in_cache(query, top_k)

        except Exception as e:
            print(f"❌ Ошибка поиска: {e}")
            return []

    def _search_in_cache(self, query, top_k=5):
        """Поиск в кеше по ключевым словам"""
        if not self._all_docs_cache:
            print("⚠️ Кеш пуст")
            return []
        
        print(f"🔍 Поиск в кеше из {len(self._all_docs_cache)} документов...")
        
        query_words = set(w for w in query.lower().split() if len(w) > 2)
        if not query_words:
            return []

        scores = []
        for doc in self._all_docs_cache:
            text = doc.get('text', '').lower()
            score = sum(1 for word in query_words if word in text)
            if score > 0:
                scores.append((doc, score))
        
        scores.sort(key=lambda x: x[1], reverse=True)
        
        results = []
        max_score = max(s[1] for s in scores) if scores else 1
        for doc, score in scores[:top_k]:
            result = doc.copy()
            result['score'] = score / max_score
            results.append(result)
        
        if results:
            print(f"✅ Найдено в кеше: {len(results)} документов")
        else:
            print("❌ В кеше ничего не найдено")
        return results

    def close(self):
        if self.collection:
            try:
                if hasattr(self.collection, 'close'):
                    self.collection.close()
                self.collection = None
                print("✅ Коллекция закрыта")
            except Exception as e:
                print(f"⚠️ Ошибка закрытия: {e}")
                self.collection = None

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.close()


# ============================================================
# HYBRID SEARCH (без изменений)
# ============================================================
class HybridSearch:
    def __init__(self, vector_store):
        self.vector_store = vector_store

    def get_full_context(self, query, top_k=3):
        results = self.vector_store.search(query, top_k=top_k)
        context = {
            'query': query,
            'vector_results': [],
            'graph_context': [],
            'combined_text': ''
        }
        for result in results:
            if result.get('text'):
                context['vector_results'].append({
                    'text': result['text'],
                    'score': result.get('score', 0.0),
                    'protection': result.get('protection_name'),
                    'equipment': result.get('equipment_name'),
                    'doc_id': result.get('doc_id'),
                    'metadata': result.get('metadata', {})
                })
        combined = "=== ИНФОРМАЦИЯ ИЗ ВЕКТОРНОЙ БАЗЫ ===\n\n"
        for i, vec in enumerate(context['vector_results'], 1):
            combined += f"{i}. {vec['text']}\n"
            if vec.get('protection'):
                combined += f"   → Защита: {vec['protection']}\n"
            if vec.get('equipment'):
                combined += f"   → Оборудование: {vec['equipment']}\n"
            combined += "\n"
        context['combined_text'] = combined
        return context

    def close(self):
        pass


if __name__ == "__main__":
    print("="*60)
    print("🧪 ТЕСТ ПОИСКА С ZVEC 0.6.0 (FIXED)")
    print("="*60)
    
    v_store = VectorStore(force_recreate=False)
    print(f"\n📊 Документов в базе: {v_store.get_doc_count()}")
    print(f"📊 Документов в кеше: {len(v_store._all_docs_cache)}")
    
    print("\n🔍 Тестируем поиск:")
    test_queries = ["защита", "РЗА", "трансформатор"]
    for q in test_queries:
        print(f"\n  Поиск: '{q}'")
        results = v_store.search(q, top_k=3)
        if results:
            print(f"  ✅ Найдено {len(results)} результатов")
            for r in results:
                print(f"     - {r.get('text', '')[:100]}... (score: {r.get('score', 0):.3f})")
        else:
            print(f"  ❌ Нет результатов")
    
    v_store.close()
    print("\n✅ Готово!")