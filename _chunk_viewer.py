# view_chunks_fixed.py
from vector_store import VectorStore

print("="*60)
print("📚 ПРОСМОТР ЧАНКОВ")
print("="*60)

# Открываем базу
v_store = VectorStore(force_recreate=False)

print(f"\n📊 Статистика:")
print(f"   - По счетчику: {v_store.get_doc_count()} документов")
print(f"   - В кеше: {len(v_store._all_docs_cache)} документов")

if v_store._all_docs_cache:
    print("\n" + "="*60)
    print("📄 СОДЕРЖИМОЕ ЧАНКОВ")
    print("="*60)
    
    # Показываем все чанки (или первые 20)
    chunks_to_show = min(20, len(v_store._all_docs_cache))
    
    for i, chunk in enumerate(v_store._all_docs_cache[:chunks_to_show], 1):
        print(f"\n🔹 ЧАНК #{i}")
        print("-" * 40)
        print(f"ID: {chunk.get('doc_id', 'N/A')}")
        print(f"Файл: {chunk.get('file_name', 'N/A')}")
        print(f"Тип: {chunk.get('doc_type', 'N/A')}")
        print(f"Оборудование: {chunk.get('equipment_name', 'N/A')}")
        print(f"Защита: {chunk.get('protection_name', 'N/A')}")
        print(f"Длина текста: {len(chunk.get('text', ''))} символов")
        print(f"\nТЕКСТ:")
        text = chunk.get('text', '')
        if len(text) > 500:
            print(text[:500] + "...\n(показано 500 из {len(text)} символов)")
        else:
            print(text)
        print("=" * 60)
    
    # Сохраняем в файл
    output_file = "chunks_export.txt"
    with open(output_file, 'w', encoding='utf-8') as f:
        f.write(f"Всего чанков: {len(v_store._all_docs_cache)}\n")
        f.write("="*60 + "\n\n")
        
        for i, chunk in enumerate(v_store._all_docs_cache, 1):
            f.write(f"ЧАНК #{i}\n")
            f.write(f"ID: {chunk.get('doc_id', 'N/A')}\n")
            f.write(f"Файл: {chunk.get('file_name', 'N/A')}\n")
            f.write("-"*40 + "\n")
            f.write(chunk.get('text', '') + "\n")
            f.write("="*60 + "\n\n")
    
    print(f"\n✅ Все чанки сохранены в файл: {output_file}")
    
else:
    print("\n❌ Кеш пуст. Пробуем найти чанки через поиск...")
    
    # Пробуем поискать по разным словам
    test_queries = ["защита", "РЗА", "трансформатор", "ток", "напряжение"]
    
    found_chunks = {}
    for q in test_queries:
        results = v_store.search(q, top_k=20)
        if results:
            print(f"✅ По запросу '{q}' найдено {len(results)} чанков")
            for r in results:
                doc_id = r.get('doc_id')
                if doc_id and doc_id not in found_chunks:
                    found_chunks[doc_id] = r
    
    if found_chunks:
        print(f"\n✅ Найдено уникальных чанков: {len(found_chunks)}")
        # Показываем первые 5
        for i, (doc_id, chunk) in enumerate(list(found_chunks.items())[:5], 1):
            print(f"\n🔹 Чанк #{i}")
            print(f"ID: {doc_id}")
            print(f"Файл: {chunk.get('file_name', 'N/A')}")
            print(f"Текст: {chunk.get('text', '')[:200]}...")
    else:
        print("❌ Ничего не найдено. База данных пуста или повреждена.")

v_store.close()
print("\n✅ Готово!")