from vector_store import VectorStore, HybridSearch

# Создаем экземпляр (force_recreate=True для чистого старта)
v_store = VectorStore(force_recreate=True)

# Добавляем тестовые документы (уже ваши данные)
docs = [
    {
        'text': 'МТЗ-1: Максимальная токовая защита линии 10 кВ. Уставка по току: 1200 А, выдержка времени: 0.5 с. Коэффициент чувствительности: 1.5. Защита от междуфазных КЗ.',
        'metadata': {
            'doc_id': 'MTZ-1_doc',
            'doc_type': 'setting',
            'equipment_name': 'Линия Л-1',
            'protection_name': 'МТЗ-Л1',
            'file_name': 'settings.txt',
        }
    },
    {
        'text': 'ДЗТ-Т1: Дифференциальная защита трансформатора 110/10 кВ. Уставка по току срабатывания: 800 А. Время срабатывания: 0.0 с (мгновенная). Защита от внутренних повреждений трансформатора.',
        'metadata': {
            'doc_id': 'DZT-T1_doc',
            'doc_type': 'setting',
            'equipment_name': 'Трансформатор Т-1',
            'protection_name': 'ДЗТ-Т1',
            'file_name': 'settings.txt',
        }
    },
    {
        'text': 'Уставка по напряжению для защиты минимального напряжения: 70% от номинала. Выдержка времени: 1.0 с. Применяется для защиты двигателей от снижения напряжения.',
        'metadata': {
            'doc_id': 'UV_doc',
            'doc_type': 'setting',
            'equipment_name': 'Двигатель М-1',
            'protection_name': 'ЗМН-1',
            'file_name': 'voltage_settings.txt',
        }
    }
]

print("\n📄 Добавление документов...")
for doc in docs:
    v_store.add_document(doc['text'], doc['metadata'])

print("\n🔍 Тестирование поиска...")
test_queries = [
    "Какая уставка по току у защиты трансформатора?",
    "Что такое максимальная токовая защита?"
]

for query in test_queries:
    print(f"\n{'='*50}")
    print(f"❓ {query}")
    print('='*50)
    
    results = v_store.search(query, top_k=2)
    for r in results:
        print(f"\n📄 {r.get('doc_id')} (score: {r.get('score'):.3f})")
        print(f"   {r.get('text')[:100]}...")
        if r.get('protection_name'):
            print(f"   → Защита: {r.get('protection_name')}")

v_store.close()
print("\n✅ Готово!")