import os
import re
import json
from pathlib import Path
from typing import List, Dict, Any, Optional, Set
import hashlib
from datetime import datetime

# Зависимости для PDF
try:
    import pdfplumber
except ImportError:
    print("⚠️ pdfplumber не установлен. Установите: pip install pdfplumber")

# Зависимости для LangChain
try:
    from langchain_text_splitters import RecursiveCharacterTextSplitter
except ImportError:
    print("⚠️ langchain-text-splitters не установлен.")


class EnhancedRZAImporter:
    """
    Расширенный импортер документов РЗА.
    Поддерживает:
    1. Корректную загрузку regex из JSON (исправляет баг с обрезкой паттернов)
    2. Извлечение классов напряжения, реле, панелей
    3. Экспорт связей для Neo4j
    4. Оптимизированный чанкинг для Zvec
    """

    DEFAULT_THESAURUS = "rza_thesaurus.json"

    def __init__(self, agent=None, chunk_size=800, chunk_overlap=100, thesaurus_path: Optional[str] = None):
        self.agent = agent
        self.chunk_size = chunk_size
        self.chunk_overlap = chunk_overlap
        
        # Загрузка и компиляция тезауруса
        self.thesaurus_raw = self._load_thesaurus(thesaurus_path)
        self.protection_patterns = self._compile_patterns(self.thesaurus_raw, "protection_types")
        self.equipment_patterns = self._compile_patterns(self.thesaurus_raw, "equipment_types")
        self.voltage_patterns = self._compile_patterns(self.thesaurus_raw, "voltage_levels")
        self.relay_patterns = self._compile_patterns(self.thesaurus_raw, "relay_types")
        self.setting_patterns = self._compile_patterns(self.thesaurus_raw, "settings")
        self.standard_patterns = self._compile_patterns(self.thesaurus_raw, "standards")
        
        self.ocr_corrections = self.thesaurus_raw.get("ocr_corrections", {}).get("replacements", {})
        self.doc_type_keywords = self.thesaurus_raw.get("doc_types", {}).get("keywords", {})
        self.section_markers = self.thesaurus_raw.get("section_markers", {}).get("headers", [])

        # Инициализация сплиттера
        self.text_splitter = RecursiveCharacterTextSplitter(
            chunk_size=chunk_size,
            chunk_overlap=chunk_overlap,
            length_function=len,
            separators=["\n\n", "\n", ". ", "! ", "? ", "; ", ", ", " ", ""],
            add_start_index=True,
        )
        
        # Буфер для сбора графовых связей
        self.graph_relations_buffer = []

    def _load_thesaurus(self, path: Optional[str]) -> Dict:
        if path is None:
            path = Path(__file__).parent / self.DEFAULT_THESAURUS
        else:
            path = Path(path)
            
        if path.exists():
            try:
                with open(path, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                print(f"✅ Тезаурус загружен: {path.name}")
                return data
            except Exception as e:
                print(f"❌ Ошибка загрузки тезауруса: {e}")
        return {}

    def _compile_patterns(self, thesaurus: Dict, category: str) -> List[Dict]:
        """Компилирует regex из строк JSON в объекты re.Pattern"""
        compiled = []
        items = thesaurus.get(category, {}).get("patterns", [])
        for item in items:
            pattern_str = item.get("regex") or item.get("abbr")
            if not pattern_str:
                continue
            try:
                # Исправляем двойное экранирование из JSON если нужно
                clean_pattern = pattern_str.replace("\\\\", "\\")
                compiled.append({
                    "pattern": re.compile(clean_pattern, re.IGNORECASE),
                    "meta": item
                })
            except re.error as e:
                print(f"⚠️ Неверный regex в {category}: {pattern_str} ({e})")
        return compiled

    def _clean_text(self, text: str) -> str:
        if not text:
            return ""
        # Склеивание переносов
        text = re.sub(r"(\w+)-\s*\n\s*(\w+)", r"\1\2", text)
        text = re.sub(r"(?<=[а-яёa-z])\n(?=[а-яёa-z])", " ", text)
        text = re.sub(r"\s+", " ", text)
        
        # OCR-коррекция (сортируем по длине ключа, чтобы длинные заменялись первыми)
        sorted_corrections = sorted(self.ocr_corrections.items(), key=lambda x: len(x[0]), reverse=True)
        for wrong, correct in sorted_corrections:
            text = text.replace(wrong, correct)
            
        return text.strip()

    def extract_entities(self, text: str) -> Dict[str, Any]:
        """Извлекает ВСЕ сущности из текста чанка"""
        entities = {
            "protections": [],
            "equipment": [],
            "voltages": [],
            "relays": [],
            "settings": {},
            "standards": [],
            "doc_type": "technical_documentation"
        }

        # Защиты
        for item in self.protection_patterns:
            matches = item["pattern"].findall(text)
            if matches:
                name = item["meta"].get("name", "Защита")
                entities["protections"].append(name)

        # Оборудование
        for item in self.equipment_patterns:
            match = item["pattern"].search(text)
            if match:
                entities["equipment"].append({
                    "text": match.group(0),
                    "type": item["meta"].get("type"),
                    "label": item["meta"].get("label")
                })

        # Напряжение
        for item in self.voltage_patterns:
            matches = item["pattern"].findall(text)
            if matches:
                entities["voltages"].extend(matches)

        # Реле и панели
        for item in self.relay_patterns:
            match = item["pattern"].search(text)
            if match:
                entities["relays"].append({
                    "text": match.group(0),
                    "type": item["meta"].get("type")
                })

        # Уставки
        for item in self.setting_patterns:
            match = item["pattern"].search(text)
            if match:
                field = item["meta"]["field"]
                entities["settings"][field] = match.group(1)

        # Стандарты
        for item in self.standard_patterns:
            match = item["pattern"].search(text)
            if match:
                entities["standards"].append(match.group(0))

        # Тип документа
        text_lower = text.lower()
        scores = {}
        for doc_type, keywords in self.doc_type_keywords.items():
            score = sum(1 for kw in keywords if kw.lower() in text_lower)
            if score > 0:
                scores[doc_type] = score
        if scores:
            entities["doc_type"] = max(scores, key=scores.get)

        # Дедупликация
        entities["protections"] = list(set(entities["protections"]))
        entities["voltages"] = list(set(entities["voltages"]))
        entities["standards"] = list(set(entities["standards"]))
        
        return entities

    def chunk_document(self, text: str, base_metadata: Dict) -> List[Dict]:
        """Разбиение на чанки с обогащением метаданными"""
        if not text or len(text) < 50:
            return []

        chunks = []
        raw_chunks = self.text_splitter.split_text(text)

        for i, chunk_text in enumerate(raw_chunks):
            if len(chunk_text.strip()) < 20:
                continue
                
            # Извлекаем сущности конкретно для этого чанка
            entities = self.extract_entities(chunk_text)
            
            # Формируем метаданные для Zvec
            chunk_meta = {
                **base_metadata,
                "chunk_index": i,
                "total_chunks": len(raw_chunks),
                "doc_type": entities["doc_type"],
                "protection_names": entities["protections"],
                "equipment_names": [e["text"] for e in entities["equipment"]],
                "voltage_levels": entities["voltages"],
                "relay_types": [r["text"] for r in entities["relays"]],
                "standards": entities["standards"],
                **entities["settings"]
            }

            chunks.append({
                "text": chunk_text,
                "metadata": chunk_meta,
                "entities": entities  # Сохраняем для построения графа
            })

        return chunks

    def build_graph_relations(self, chunks: List[Dict], source_doc: str):
        """Строит связи для Neo4j на основе извлеченных сущностей"""
        relations = []
        
        for chunk in chunks:
            ents = chunk["entities"]
            
            # Связь: Защита -> Оборудование
            for prot in ents["protections"]:
                for eq in ents["equipment"]:
                    relations.append({
                        "start": {"label": "Protection", "key": "name", "value": prot},
                        "end": {"label": "Equipment", "key": "name", "value": eq["text"]},
                        "type": "PROTECTS",
                        "source": source_doc
                    })
                    
            # Связь: Защита -> Напряжение
            for prot in ents["protections"]:
                for volt in ents["voltages"]:
                    relations.append({
                        "start": {"label": "Protection", "key": "name", "value": prot},
                        "end": {"label": "VoltageLevel", "key": "label", "value": f"{volt} кВ"},
                        "type": "APPLIES_TO_VOLTAGE",
                        "source": source_doc
                    })

            # Связь: Документ -> Стандарт
            for std in ents["standards"]:
                relations.append({
                    "start": {"label": "Document", "key": "title", "value": source_doc},
                    "end": {"label": "Standard", "key": "code", "value": std},
                    "type": "COMPLIES_WITH",
                    "source": source_doc
                })

        self.graph_relations_buffer.extend(relations)
        return relations

    def export_neo4j_json(self, output_path: str):
        """Экспортирует накопленные связи в формат для Neo4j"""
        unique_rels = []
        seen = set()
        for r in self.graph_relations_buffer:
            key = f"{r['start']['value']}|{r['type']}|{r['end']['value']}"
            if key not in seen:
                seen.add(key)
                unique_rels.append({"type": "relationship", **r})
                
        with open(output_path, 'w', encoding='utf-8') as f:
            json.dump(unique_rels, f, ensure_ascii=False, indent=2)
        print(f"✅ Экспортировано {len(unique_rels)} связей в {output_path}")

    # === Методы интеграции с агентом/Zvec ===
    
    def import_file(self, file_path: str, agent=None) -> List[str]:
        if agent:
            self.agent = agent
            
        if not os.path.exists(file_path):
            print(f"❌ Файл не найден: {file_path}")
            return []

        print(f"📄 Обработка: {file_path}")
        
        # 1. Извлечение текста (упрощено для примера)
        text = ""
        ext = Path(file_path).suffix.lower()
        if ext == '.pdf':
            with pdfplumber.open(file_path) as pdf:
                pages = [p.extract_text() or "" for p in pdf.pages]
                text = "\n\n".join(pages)
        elif ext == '.txt':
            with open(file_path, 'r', encoding='utf-8') as f:
                text = f.read()
                
        text = self._clean_text(text)
        
        # 2. Чанкинг и извлечение сущностей
        base_meta = {"source_file": Path(file_path).name}
        chunks = self.chunk_document(text, base_meta)
        
        # 3. Построение графа
        self.build_graph_relations(chunks, Path(file_path).name)
        
        # 4. Индексация в Zvec (если есть агент)
        added_ids = []
        if self.agent and hasattr(self.agent, 'v_store'):
            for chunk in chunks:
                try:
                    doc_id = self.agent.v_store.add_document(chunk['text'], chunk['metadata'])
                    if doc_id:
                        added_ids.append(doc_id)
                except Exception as e:
                    print(f"⚠️ Ошибка индексации: {e}")
                    
        print(f"✅ Обработано {len(chunks)} чанков, найдено {len(self.graph_relations_buffer)} связей")
        return added_ids


# === Пример использования ===
if __name__ == "__main__":
    importer = EnhancedRZAImporter(chunk_size=800)
    
    # Импорт книги
    if os.path.exists("bibl-rza.pdf"):
        importer.import_file("bibl-rza.pdf")
        
    # Экспорт графа
    importer.export_neo4j_json("neo4j_rza_relations.json")