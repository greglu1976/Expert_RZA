# test_architecture.py
import sys
import time

def test_architecture():
    print("=" * 70)
    print("🧪 ТЕСТИРОВАНИЕ АРХИТЕКТУРЫ RAG СИСТЕМЫ")
    print("=" * 70)

    # ---------------------------------------------------------
    # ШАГ 1: Импорт компонентов
    # ---------------------------------------------------------
    print("\n[1/5] Импорт библиотек...")
    try:
        from agent import RelayAgent
        from pdf_importer import PDFImporter
        print("✅ Все модули импортированы успешно")
    except Exception as e:
        print(f"❌ Ошибка импорта: {e}")
        return

    # ---------------------------------------------------------
    # ШАГ 2: Инициализация агента и БД (Force recreate!)
    # ---------------------------------------------------------
    print("\n[2/5] Инициализация агента и векторной базы (чистый старт)...")
    try:
        # ВНИМАНИЕ: force_recreate=True очистит старую базу для чистоты теста!
        agent = RelayAgent(use_gpu=False, force_recreate=True)
        print("✅ Агент и база данных инициализированы")
    except Exception as e:
        print(f"❌ Ошибка инициализации: {e}")
        return

    # ---------------------------------------------------------
    # ШАГ 3: Тест Тезауруса и Нарезки (Чанкинга)
    # ---------------------------------------------------------
    print("\n[3/5] Тест парсинга и тезауруса (PDFImporter)...")
    
    # Специально собранный текст с "подвохами":
    # 1. Опечатка "МТ3" вместо "МТЗ" (должен исправить OCR-корректор)
    # 2. Новый формат уставки "Iуст = 850А" (должна сработать новая регулярка, если вы её добавили)
    synthetic_text = """
    Подстанция 110/10 кВ "Северная". Оборудование: Трансформатор Т-1.
    На трансформаторе установлена защита МТ3-Т1 (максимальная токовая защита).
    Расчет параметров: Ток срабатывания Iуст = 850А. Выдержка времени tсз = 2.0 с.
    Коэффициент чувствительности составляет 1.5, что соответствует ПУЭ.
    """
    
    importer = PDFImporter(agent=agent)
    
    # Извлекаем метаданные
    metadata = importer.extract_metadata_from_text(synthetic_text)
    metadata['file_name'] = 'test_synthetic.txt'
    
    print(f"   📝 Извлеченные метаданные:")
    print(f"      - Оборудование: {metadata.get('equipment', 'НЕ НАЙДЕНО')}")
    print(f"      - Защита: {metadata.get('protection_name', 'НЕ НАЙДЕНО')}")
    print(f"      - Тип документа: {metadata.get('doc_type', 'НЕ НАЙДЕНО')}")
    # Если вы добавили регулярку для Iуст, проверяем её здесь:
    if 'current_setting' in metadata:
        print(f"      - Уставка тока (НОВАЯ РЕГУЛЯРКА): {metadata['current_setting']} А ✅")
    else:
        print(f"      - Уставка тока: Не извлечена (добавьте регулярку для 'Iуст = ...' в тезаурус, если нужно)")

    # Нарезаем на чанки
    chunks = importer.chunk_document(synthetic_text, metadata)
    print(f"   ✂️ Создано чанков: {len(chunks)}")
    if chunks:
        print(f"   📄 Текст первого чанка (проверьте исправление 'МТ3' -> 'МТЗ'):")
        print(f"   «{chunks[0]['text'][:150]}...»")

    # ---------------------------------------------------------
    # ШАГ 4: Тест Векторной Базы (ZVEC)
    # ---------------------------------------------------------
    print("\n[4/5] Тест записи и поиска в Vector Store (ZVEC)...")
    try:
        # Пишем в базу
        for chunk in chunks:
            agent.v_store.add_document(chunk['text'], chunk['metadata'])
            
        db_count = agent.v_store.get_doc_count()
        print(f"   ✅ Документов записано в БД: {db_count}")
        
        # Ищем в базе
        search_results = agent.v_store.search("какая уставка тока у защиты трансформатора", top_k=1)
        
        if search_results:
            print(f"   ✅ Векторный поиск РАБОТАЕТ! Найдено результатов: {len(search_results)}")
            print(f"   🎯 Лучший результат (Score: {search_results[0].get('score', 0):.3f}):")
            print(f"   «{search_results[0].get('text', '')[:100]}...»")
        else:
            print(f"   ❌ Векторный поиск ВЕРНУЛ ПУСТОТУ. Проблема в ZVEC!")
            
    except Exception as e:
        print(f"   ❌ Ошибка при работе с ZVEC: {e}")
        import traceback
        traceback.print_exc()

    # ---------------------------------------------------------
    # ШАГ 5: Тест LLM Генерации (Полный цикл RAG)
    # ---------------------------------------------------------
    print("\n[5/5] Тест генерации ответа LLM (Полный цикл)...")
    try:
        question = "Какая уставка по току у защиты трансформатора Т-1 и какова выдержка времени?"
        print(f"   ❓ Вопрос: {question}")
        
        start_time = time.time()
        answer, sources = agent.ask(question, top_k=1)
        elapsed = time.time() - start_time
        
        print(f"\n   🤖 Ответ агента ({elapsed:.1f} сек):")
        print(f"   ➡️ {answer}")
        
        # Проверяем, не перевел ли модель аббревиатуру на латиницу
        if "MTZ" in answer or "ARNT" in answer:
            print("   ⚠️ ВНИМАНИЕ: Модель снова перевела аббревиатуры на латиницу!")
        elif "МТЗ" in answer or "850" in answer:
            print("   ✅ Ответ логичный и на русском языке!")
            
        if sources:
            print(f"   📚 Источников использовано: {len(sources)}")
            
    except Exception as e:
        print(f"   ❌ Ошибка генерации: {e}")

    # ---------------------------------------------------------
    # Завершение
    # ---------------------------------------------------------
    agent.close()
    print("\n" + "=" * 70)
    print("🏁 ТЕСТ ЗАВЕРШЕН")
    print("=" * 70)
    print("Анализируйте логи выше. Если все шаги с ✅ — архитектура рабочая.")
    print("Можете смело загружать реальные PDF файлы!")


if __name__ == "__main__":
    test_architecture()