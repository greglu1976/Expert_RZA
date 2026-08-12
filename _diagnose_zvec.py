# diagnose_zvec.py
import zvec
import os
from pathlib import Path

print("="*60)
print("🔍 ДИАГНОСТИКА ZVEC")
print("="*60)

# 1. Проверяем версию zvec
print(f"\n📦 Версия zvec: {zvec.__version__ if hasattr(zvec, '__version__') else 'неизвестна'}")
print(f"📦 Доступные атрибуты zvec: {[attr for attr in dir(zvec) if not attr.startswith('_')]}")

# 2. Проверяем коллекцию
collection_path = "./zvec_data/relay_docs"

if Path(collection_path).exists():
    print(f"\n✅ Коллекция существует: {collection_path}")
    
    # Пробуем открыть
    try:
        if hasattr(zvec, 'open'):
            collection = zvec.open(collection_path)
            print("✅ Открыто через zvec.open()")
        elif hasattr(zvec, 'Collection') and hasattr(zvec.Collection, 'open'):
            collection = zvec.Collection.open(collection_path)
            print("✅ Открыто через zvec.Collection.open()")
        else:
            print("❌ Не найден метод открытия")
            collection = None
        
        if collection:
            print("\n🔍 Информация о коллекции:")
            
            # Проверяем методы
            methods = ['count', 'get_all', 'scan', 'list_ids', 'size']
            for method in methods:
                if hasattr(collection, method):
                    try:
                        result = getattr(collection, method)()
                        if method == 'count':
                            print(f"  ✅ count(): {result}")
                        elif method == 'size':
                            print(f"  ✅ size(): {result}")
                        else:
                            print(f"  ✅ {method}(): {type(result)} - {len(result) if hasattr(result, '__len__') else result}")
                    except Exception as e:
                        print(f"  ❌ {method}(): {e}")
            
            # Проверяем схему
            if hasattr(collection, 'schema'):
                try:
                    schema = collection.schema()
                    print(f"  ✅ schema(): {schema}")
                except:
                    pass
            
            # Пробуем получить первый документ
            print("\n🔍 Пробуем получить документы разными способами:")
            
            # Способ 1: через query с вектором
            try:
                if hasattr(zvec, 'Query'):
                    # Создаем нулевой вектор
                    zero_vector = [0.0] * 384
                    query = zvec.Query("embedding", zero_vector, 10)
                    results = collection.query(query)
                    if results and hasattr(results, 'docs'):
                        print(f"  ✅ Query с нулевым вектором: {len(results.docs)} документов")
                        for doc in results.docs[:2]:
                            print(f"    - ID: {doc.id}")
                            if hasattr(doc, 'fields'):
                                print(f"      Поля: {list(doc.fields.keys())}")
                else:
                    print("  ❌ zvec.Query не найден")
            except Exception as e:
                print(f"  ❌ Query с нулевым вектором: {e}")
            
            # Способ 2: через search
            try:
                if hasattr(collection, 'search'):
                    # Случайный вектор
                    import random
                    random_vector = [random.random() for _ in range(384)]
                    results = collection.search(vector=random_vector, vector_field="embedding", limit=10)
                    if results:
                        print(f"  ✅ search() с случайным вектором: {len(results)} документов")
                    else:
                        print("  ❌ search() вернул None")
            except Exception as e:
                print(f"  ❌ search(): {e}")
            
            # Закрываем
            try:
                collection.close()
            except:
                pass
    except Exception as e:
        print(f"❌ Ошибка открытия: {e}")
        import traceback
        traceback.print_exc()
else:
    print(f"❌ Коллекция не найдена: {collection_path}")
    
# 3. Проверяем файлы
print(f"\n📁 Содержимое папки zvec_data:")
zvec_path = Path("./zvec_data")
if zvec_path.exists():
    for item in zvec_path.rglob("*"):
        if item.is_file():
            size = item.stat().st_size
            print(f"  {item.relative_to(zvec_path)} ({size} bytes)")
else:
    print("  Папка zvec_data не найдена")

print("\n✅ Диагностика завершена")