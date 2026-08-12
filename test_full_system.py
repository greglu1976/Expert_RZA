# test_full_system.py
import os
from pdf_importer import EnhancedRelayAgent

def test_system():
    print("="*60)
    print("🧪 Тестирование полной системы")
    print("="*60)
    
    # Создаем агента
    agent = EnhancedRelayAgent(use_gpu=False, force_recreate=True)
    
    # Проверяем наличие PDF
    pdf_path = "87526.pdf"
    if os.path.exists(pdf_path):
        print(f"\n📄 Импорт {pdf_path}...")
        doc_ids = agent.import_pdf(pdf_path)
        print(f"✅ Импортировано {len(doc_ids)} чанков")
        
        # Проверяем вопросы
        questions = [
            "О чем этот документ?",
            "Какие типы релейной защиты описаны?",
            "Какие параметры (уставки) указаны?",
        ]
        
        for q in questions:
            print(f"\n❓ {q}")
            answer, sources = agent.ask(q, top_k=3)
            print(f"💡 {answer[:200]}...")
            print(f"📚 Найдено источников: {len(sources)}")
            print("-"*40)
    else:
        print(f"⚠️ Файл {pdf_path} не найден")
        print("Создайте тестовый документ или укажите правильный путь")

if __name__ == "__main__":
    test_system()