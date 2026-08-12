# agent.py
from vector_store import VectorStore, HybridSearch
from transformers import AutoTokenizer, AutoModelForCausalLM
import torch
import warnings
warnings.filterwarnings('ignore')

from config import Config
import re


class RelayAgent:
    def __init__(self, use_gpu=False, force_recreate=False):
        """Инициализация агента для релейной защиты"""
        print("🚀 Инициализация агента РЗА...")
        
        # Используем конфигурацию
        self.config = Config()
        
        # 1. Загружаем векторное хранилище
        self.v_store = VectorStore(
            db_path=str(self.config.ZVEC_DATA_DIR),
            force_recreate=force_recreate
        )
        self.hybrid = HybridSearch(self.v_store)
        
        # 2. Загружаем локальную LLM
        print("📥 Загрузка языковой модели...")
        model_name = self.config.LLM_MODEL
        
        self.tokenizer = AutoTokenizer.from_pretrained(
            model_name,
            trust_remote_code=True,
            padding_side="left"
        )
        
        if self.tokenizer.pad_token is None:
            self.tokenizer.pad_token = self.tokenizer.eos_token
        
        self.model = AutoModelForCausalLM.from_pretrained(
            model_name,
            torch_dtype=torch.float16 if use_gpu and torch.cuda.is_available() else torch.float32,
            device_map="auto" if use_gpu and torch.cuda.is_available() else None,
            trust_remote_code=True,
            low_cpu_mem_usage=True
        )
        
        self.device = "cuda" if use_gpu and torch.cuda.is_available() else "cpu"
        print(f"✅ Модель загружена, устройство: {self.device}")

    def add_documents(self, docs):
        """Добавление документов в векторную базу"""
        print("\n📄 Добавление документов в векторную базу...")
        if self.v_store is None:
            print("❌ VectorStore не инициализирован")
            return
        
        for doc in docs:
            try:
                self.v_store.add_document(doc['text'], doc['metadata'])
            except Exception as e:
                print(f"❌ Ошибка при добавлении документа: {e}")
        print("✅ Документы добавлены")

    def _extract_answer(self, full_response, prompt_text=None):
        """Извлечение ответа (оптимизировано для Qwen и других современных LLM)"""
        if not full_response:
            return "❌ Модель не сгенерировала ответ. Попробуйте переформулировать вопрос."
        
        # Очищаем от специфичных токенов чата Qwen, если они вдруг остались
        full_response = full_response.replace("<|im_start|>", "").replace("<|im_end|>", "").strip()
        
        # Удаляем возможные остатки ролей
        for role in ["system", "user", "assistant"]:
            full_response = full_response.replace(f"{role}\n", "").strip()

        # Если модель вдруг начала писать "Ответ:" - берем текст после этого
        patterns = [
            r"### ОТВЕТ:\s*([\s\S]*?)$",
            r"### Ответ:\s*([\s\S]*?)$",
            r"Ответ:\s*([\s\S]*?)$"
        ]
        
        for pattern in patterns:
            match = re.search(pattern, full_response, re.IGNORECASE)
            if match and len(match.group(1).strip()) > 5:
                return match.group(1).strip()

        # Если паттерны не сработали, но текст нормальный — просто возвращаем его
        if len(full_response) > 10:
            return full_response
            
        return "❌ Не удалось извлечь ответ из генерации модели. Попробуйте переформулировать вопрос."


    def ask(self, question, top_k=3, max_new_tokens=512):
        """Задать вопрос агенту. Возвращает (answer, sources)."""
        print(f"\n❓ Вопрос: {question}")
        print("-" * 50)

        # Проверяем, что векторное хранилище инициализировано
        if self.v_store is None:
            error_msg = "❌ Векторное хранилище не инициализировано. Перезапустите агента."
            print(error_msg)
            return error_msg, []

        try:
            # 1. Получаем контекст из гибридного поиска
            context = self.hybrid.get_full_context(question, top_k=top_k)
        except Exception as e:
            error_msg = f"❌ Ошибка при поиске в базе: {e}"
            print(error_msg)
            return error_msg, []

        if not context['vector_results']:
            print("❌ Нет релевантной информации в базе")
            return "❌ Не найдено релевантной информации по вашему запросу.", []

        # 2. Формируем промпт
        system_prompt = """Ты — эксперт по релейной защите и автоматике (РЗА).

        ВАЖНЫЕ ПРАВИЛА:
        1. ОТВЕЧАЙ ТОЛЬКО на основе предоставленного КОНТЕКСТА
        2. ЕСЛИ В КОНТЕКСТЕ НЕТ ИНФОРМАЦИИ — скажи "У меня нет информации по этому вопросу"
        3. НЕ ПРИДУМЫВАЙ И НЕ ДОМЫСЛИВАЙ факты
        4. НЕ ИСПОЛЬЗУЙ общие знания — только информация из контекста
        5. Если аббревиатура не расшифрована в контексте — скажи об этом

        Отвечай четко, по делу, используя только предоставленный контекст.
        Используй русский язык.
        Будь краток, но информативен."""

        user_prompt = f"""### КОНТЕКСТ (информация из документации по РЗА):
{context['combined_text']}

### ВОПРОС:
{question}

### ОТВЕТ (на русском, кратко и по делу):"""

        # 3. Форматируем для чата
        try:
            prompt_text = self.tokenizer.apply_chat_template(
                [{"role": "system", "content": system_prompt},
                 {"role": "user", "content": user_prompt}],
                tokenize=False,
                add_generation_prompt=True
            )
        except Exception:
            prompt_text = f"{system_prompt}\n\n{user_prompt}"

        # 4. Генерируем ответ
        try:
            inputs = self.tokenizer(
                prompt_text,
                return_tensors="pt",
                truncation=True,
                max_length=4096,
                padding=True
            )

            if self.device != "cpu" and torch.cuda.is_available():
                inputs = {k: v.to(self.device) for k, v in inputs.items()}

            with torch.no_grad():
                outputs = self.model.generate(
                    **inputs,
                    max_new_tokens=max_new_tokens,
                    temperature=0.7,
                    do_sample=True,
                    pad_token_id=self.tokenizer.eos_token_id,
                    eos_token_id=self.tokenizer.eos_token_id,
                    repetition_penalty=1.1
                )

            # ВАЖНО: Берем только НОВЫЕ токены, отсекая входной промпт
            new_tokens = outputs[0][inputs['input_ids'].shape[1]:]
            full_response = self.tokenizer.decode(new_tokens, skip_special_tokens=True)
            
            if not full_response or len(full_response.strip()) < 3:
                return "❌ Модель не сгенерировала ответ. Попробуйте еще раз.", []


        except Exception as e:
            error_msg = f"❌ Ошибка при генерации ответа: {e}"
            print(error_msg)
            return error_msg, []

        # 5. Извлекаем ответ с помощью улучшенного метода
        answer = self._extract_answer(full_response, prompt_text)
        
        # Дополнительная проверка: если ответ содержит промпт, пытаемся очистить
        if "### КОНТЕКСТ" in answer or "### ВОПРОС" in answer:
            # Пробуем взять последнюю часть
            parts = answer.split("### ОТВЕТ")
            if len(parts) > 1:
                answer = parts[-1].strip()
            else:
                # Берем последние 500 символов
                answer = answer[-500:].strip()

        # Если ответ все еще слишком длинный или содержит мусор
        if len(answer) > 1000:
            # Пробуем найти нормальные предложения
            sentences = re.split(r'[.!?]\s+', answer)
            if len(sentences) > 3:
                answer = '. '.join(sentences[:3]) + '.'

        print(f"\n💡 {answer}")

        # ✅ Build structured sources list to return
        sources = []
        print("\n📚 Источники:")
        for i, result in enumerate(context['vector_results'][:top_k], 1):
            score = result.get('score', 0)
            text = result.get('text', '')[:80]
            meta = result.get('metadata', {})
            source_entry = {
                'rank': i,
                'score': round(score, 3),
                'text_preview': text,
                'doc_id': meta.get('doc_id', 'N/A'),
                'equipment': meta.get('equipment_name', 'N/A'),
                'protection': meta.get('protection_name', 'N/A'),
                'file': meta.get('file_name', 'N/A'),
            }
            sources.append(source_entry)
            print(f"  {i}. [{score:.3f}] {text}...")

        return answer, sources

    def close(self):
        """Закрытие всех соединений"""
        try:
            if hasattr(self, 'hybrid') and self.hybrid:
                self.hybrid.close()
        except Exception as e:
            print(f"⚠️ Ошибка при закрытии hybrid: {e}")
        
        try:
            if hasattr(self, 'v_store') and self.v_store:
                self.v_store.close()
        except Exception as e:
            print(f"⚠️ Ошибка при закрытии v_store: {e}")

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.close()


# Пример использования
if __name__ == "__main__":
    print("=" * 60)
    print("🤖 Агент-эксперт по релейной защите")
    print("=" * 60)

    with RelayAgent(use_gpu=False, force_recreate=True) as agent:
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
            }
        ]

        agent.add_documents(docs)

        questions = [
            "Какая уставка по току у защиты трансформатора?",
            "Что такое максимальная токовая защита и для чего она используется?",
            "Какая защита установлена на линии 10 кВ?"
        ]

        for q in questions:
            answer, sources = agent.ask(q, top_k=2)
            print(f"\nОтвет: {answer}")
            print(f"Источников найдено: {len(sources)}")
            print("\n" + "=" * 60 + "\n")

    print("✅ Готово!")