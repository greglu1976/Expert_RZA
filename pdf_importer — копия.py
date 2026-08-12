# pdf_importer.py
import os
import re
import json
from pathlib import Path
from typing import List, Dict, Any, Optional
import pdfplumber
from langchain_text_splitters import RecursiveCharacterTextSplitter
import hashlib
from datetime import datetime


class PDFImporter:
    """Класс для импорта и обработки PDF, TXT, DOCX документов по РЗА"""

    SUPPORTED_EXTENSIONS = {'.pdf', '.txt', '.text', '.docx'}
    DEFAULT_THESAURUS = "rza_thesaurus.json"

    def __init__(self, agent=None, chunk_size=800, chunk_overlap=100, thesaurus_path: Optional[str] = None):
        self.agent = agent
        self.chunk_size = chunk_size
        self.chunk_overlap = chunk_overlap

        # Загрузка тезауруса
        self.thesaurus = self._load_thesaurus(thesaurus_path)
        self.protection_patterns = self._build_protection_patterns()
        self.equipment_patterns = self._build_equipment_patterns()
        self.setting_patterns = self._build_setting_patterns()
        self.standard_patterns = self._build_standard_patterns()
        self.ocr_corrections = self.thesaurus.get("ocr_corrections", {}).get("replacements", {})
        self.doc_type_keywords = self.thesaurus.get("doc_types", {}).get("keywords", {})
        self.section_markers = self.thesaurus.get("section_markers", {})

        # Настройки для разделения текста - оптимизированы для больших документов
        self.text_splitter = RecursiveCharacterTextSplitter(
            chunk_size=chunk_size,
            chunk_overlap=chunk_overlap,
            length_function=len,
            separators=["\n\n", "\n", ". ", "! ", "? ", "; ", ", ", " ", ""],
            add_start_index=True,
        )

    def _load_thesaurus(self, thesaurus_path: Optional[str] = None) -> Dict[str, Any]:
        if thesaurus_path is None:
            script_dir = Path(__file__).parent
            thesaurus_path = script_dir / self.DEFAULT_THESAURUS
        else:
            thesaurus_path = Path(thesaurus_path)

        if thesaurus_path.exists():
            try:
                with open(thesaurus_path, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                print(f"✅ Тезаурус загружен: {thesaurus_path}")
                return data
            except Exception as e:
                print(f"⚠️ Ошибка загрузки тезауруса: {e}. Используем fallback.")

        return self._fallback_thesaurus()

    def _fallback_thesaurus(self) -> Dict[str, Any]:
        return {
            "protection_types": {"patterns": [{"abbr": r"(МТЗ|ДЗТ|ТО|ЗНН|ЗМН|ДФЗ|ОЗЗ|АПВ|УРОВ)[-\s]*[А-Я0-9]+", "name": "Защита"}]},
            "equipment_types": {"patterns": [{"regex": r"(трансформатор|линия|двигатель|генератор|шин[ыа]|кабель)", "type": "Equipment"}]},
            "settings": {"patterns": [{"field": "current_setting", "regex": r"(\d+[\.,]?\d*)\s*[Аа]", "unit": "А"}]},
            "standards": {"patterns": [{"regex": r"(ГОСТ\s*[\d-]+)", "type": "ГОСТ"}]},
            "ocr_corrections": {"replacements": {"МТ3": "МТЗ", "Д3Т": "ДЗТ"}},
            "doc_types": {"keywords": {"settings": ["уставк"], "instruction": ["инструкц"]}},
            "section_markers": {"headers": [], "tables": [], "formulas": []}
        }

    def _build_protection_patterns(self) -> Dict[str, str]:
        patterns = {}
        for item in self.thesaurus.get("protection_types", {}).get("patterns", []):
            key = item.get("abbr", "").split("[")[0].replace("\\s*", "_").replace("-", "_")
            if key:
                patterns[key] = item["abbr"]
        return patterns

    def _build_equipment_patterns(self) -> Dict[str, str]:
        patterns = {}
        for item in self.thesaurus.get("equipment_types", {}).get("patterns", []):
            key = item.get("type", "equipment")
            patterns[key] = item["regex"]
        return patterns

    def _build_setting_patterns(self) -> Dict[str, str]:
        patterns = {}
        for item in self.thesaurus.get("settings", {}).get("patterns", []):
            key = item.get("field", "setting")
            patterns[key] = item["regex"]
        return patterns

    def _build_standard_patterns(self) -> List[str]:
        return [item["regex"] for item in self.thesaurus.get("standards", {}).get("patterns", [])]

    def _clean_text(self, text: str) -> str:
        if not text:
            return ""
        # Объединяем разорванные слова
        text = re.sub(r"(\w+)-\s*\n\s*(\w+)", r"\1\2", text)
        # Убираем лишние переносы
        text = re.sub(r"(?<=[а-яёa-z])\n(?=[а-яёa-z])", " ", text)
        # Нормализуем пробелы
        text = re.sub(r"\s+", " ", text)
        # OCR-коррекция
        for wrong, correct in self.ocr_corrections.items():
            text = text.replace(wrong, correct)
        return text.strip()

    def _detect_sections(self, text: str) -> List[Dict[str, Any]]:
        """Разбивает текст на секции по заголовкам"""
        if not text:
            return [{"title": "", "text": text}]
        
        sections = []
        markers = self.section_markers.get("headers", [r"^\d+\.\s+[А-ЯA-Z]"])
        
        # Если маркеров нет, возвращаем весь текст как одну секцию
        if not markers:
            return [{"title": "Весь документ", "text": text}]
        
        combined = "|".join(f"({m})" for m in markers)
        parts = re.split(f"(?={combined})", text, flags=re.MULTILINE)

        current_title = "Введение"
        for part in parts:
            if not part or not part.strip():
                continue
            is_header = False
            for marker in markers:
                if re.match(marker, part.strip()):
                    current_title = part.strip()[:100]
                    is_header = True
                    break
            if not is_header and part.strip():
                sections.append({
                    "title": current_title,
                    "text": part.strip()
                })

        return sections if sections else [{"title": "Весь документ", "text": text}]

    def extract_metadata_from_text(self, text: str) -> Dict[str, str]:
        if not text:
            return {}
            
        metadata = {}

        # Извлечение защит
        for key, pattern in self.protection_patterns.items():
            matches = re.findall(pattern, text)
            if matches:
                metadata.setdefault("protection_names", []).extend(matches)

        if "protection_names" in metadata:
            metadata["protection_names"] = list(dict.fromkeys(metadata["protection_names"]))
            metadata["protection_name"] = metadata["protection_names"][0]

        # Извлечение оборудования
        for key, pattern in self.equipment_patterns.items():
            match = re.search(pattern, text, re.IGNORECASE)
            if match:
                metadata["equipment"] = match.group(0)
                metadata["equipment_type"] = key
                break

        # Извлечение уставок
        for key, pattern in self.setting_patterns.items():
            matches = re.findall(pattern, text)
            if matches:
                metadata[key] = matches[0] if len(matches) == 1 else matches

        # Извлечение стандартов
        for pattern in self.standard_patterns:
            match = re.search(pattern, text)
            if match:
                metadata["document_standard"] = match.group(0)
                break

        # Определение типа документа
        text_lower = text.lower()
        scores = {}
        for doc_type, keywords in self.doc_type_keywords.items():
            score = sum(1 for kw in keywords if kw.lower() in text_lower)
            if score > 0:
                scores[doc_type] = score

        if scores:
            metadata["doc_type"] = max(scores, key=scores.get)
        else:
            metadata["doc_type"] = "technical_documentation"

        return metadata

    def extract_text_from_pdf(self, pdf_path: str) -> Dict[str, Any]:
        """Извлечение текста из PDF с сохранением структуры"""
        result = {
            'full_text': '',
            'pages': [],
            'metadata': {
                'file_name': Path(pdf_path).name,
                'file_size': os.path.getsize(pdf_path) if os.path.exists(pdf_path) else 0,
                'num_pages': 0,
                'import_date': datetime.now().isoformat(),
                'source': pdf_path
            }
        }

        try:
            with pdfplumber.open(pdf_path) as pdf:
                result['metadata']['num_pages'] = len(pdf.pages)
                
                # Собираем текст со всех страниц
                all_text = []
                for page_num, page in enumerate(pdf.pages, 1):
                    page_text = page.extract_text() or ''
                    page_text = self._clean_text(page_text)
                    if page_text:
                        result['pages'].append({
                            'page_num': page_num,
                            'text': page_text,
                            'tables': self._extract_tables(page)
                        })
                        all_text.append(page_text)

                result['full_text'] = '\n\n'.join(all_text)

                if pdf.metadata:
                    result['metadata'].update({
                        'title': pdf.metadata.get('Title', ''),
                        'author': pdf.metadata.get('Author', ''),
                        'subject': pdf.metadata.get('Subject', ''),
                    })

                return result

        except Exception as e:
            print(f"❌ Ошибка при обработке PDF: {e}")
            return self._extract_with_pypdf2(pdf_path)

    def _extract_tables(self, page):
        tables = []
        try:
            for table in page.extract_tables():
                if table and len(table) > 1:
                    table_text = self._table_to_text(table)
                    tables.append(table_text)
        except:
            pass
        return tables

    def _table_to_text(self, table):
        text_lines = []
        for row in table:
            if row and any(row):
                row_text = ' | '.join([str(cell) if cell else '' for cell in row])
                text_lines.append(row_text)
        return '\n'.join(text_lines)

    def _extract_with_pypdf2(self, pdf_path):
        import PyPDF2
        result = {
            'full_text': '',
            'pages': [],
            'metadata': {'file_name': Path(pdf_path).name}
        }

        try:
            with open(pdf_path, 'rb') as file:
                reader = PyPDF2.PdfReader(file)
                result['metadata']['num_pages'] = len(reader.pages)

                all_text = []
                for page_num, page in enumerate(reader.pages, 1):
                    text = page.extract_text() or ''
                    text = self._clean_text(text)
                    if text:
                        result['pages'].append({'page_num': page_num, 'text': text})
                        all_text.append(text)

                result['full_text'] = '\n\n'.join(all_text)
        except Exception as e:
            print(f"❌ Ошибка PyPDF2: {e}")
            result['full_text'] = ""

        return result

    def extract_text_from_txt(self, txt_path: str) -> Dict[str, Any]:
        result = {
            'full_text': '',
            'metadata': {
                'file_name': Path(txt_path).name,
                'file_size': os.path.getsize(txt_path) if os.path.exists(txt_path) else 0,
                'num_pages': 1,
                'import_date': datetime.now().isoformat(),
                'source': txt_path
            }
        }

        encodings = ['utf-8', 'cp1251', 'latin-1', 'utf-16']
        for enc in encodings:
            try:
                with open(txt_path, 'r', encoding=enc) as f:
                    content = f.read()
                    result['full_text'] = self._clean_text(content)
                result['metadata']['encoding'] = enc
                break
            except UnicodeDecodeError:
                continue
        else:
            raise ValueError(f"Не удалось определить кодировку файла: {txt_path}")

        return result

    def extract_text_from_docx(self, docx_path: str) -> Dict[str, Any]:
        try:
            from docx import Document
        except ImportError:
            raise ImportError("Для импорта DOCX установите: pip install python-docx")

        doc = Document(docx_path)
        paragraphs = [p.text for p in doc.paragraphs if p.text.strip()]
        full_text = '\n'.join(paragraphs)

        result = {
            'full_text': self._clean_text(full_text),
            'metadata': {
                'file_name': Path(docx_path).name,
                'file_size': os.path.getsize(docx_path) if os.path.exists(docx_path) else 0,
                'num_pages': len(doc.sections),
                'import_date': datetime.now().isoformat(),
                'source': docx_path
            }
        }

        try:
            core_props = doc.core_properties
            result['metadata'].update({
                'title': core_props.title or '',
                'author': core_props.author or '',
                'subject': core_props.subject or '',
            })
        except:
            pass

        return result

    def chunk_document(self, text: str, metadata: Dict[str, Any]) -> List[Dict[str, Any]]:
        """Умное разбиение документа на чанки"""
        if not text:
            return []

        # Если текст короткий, создаем один чанк
        if len(text) < self.chunk_size:
            return [self._make_chunk(text, metadata, "Весь документ", 0, 1)]

        chunks = []
        
        # Сначала пытаемся разбить по секциям
        sections = self._detect_sections(text)
        
        if len(sections) > 1:
            for section in sections:
                section_title = section["title"]
                section_text = section["text"]
                
                if not section_text or len(section_text) < 20:
                    continue
                
                if len(section_text) <= self.chunk_size:
                    chunks.append(self._make_chunk(
                        f"Раздел: {section_title}\n{section_text}",
                        metadata, section_title, len(chunks), 0
                    ))
                else:
                    # Разбиваем большую секцию на подчанки
                    sub_chunks = self.text_splitter.split_text(section_text)
                    for i, sub_chunk in enumerate(sub_chunks):
                        if sub_chunk and len(sub_chunk) > 20:
                            contextualized = f"Документ: {metadata.get('file_name', 'unknown')}\n"
                            if section_title:
                                contextualized += f"Раздел: {section_title}\n"
                            contextualized += f"Часть {i+1}/{len(sub_chunks)}:\n{sub_chunk}"
                            chunks.append(self._make_chunk(
                                contextualized, metadata, section_title, i, len(sub_chunks)
                            ))
        else:
            # Если секций нет, используем обычный сплиттер
            raw_chunks = self.text_splitter.split_text(text)
            for i, chunk in enumerate(raw_chunks):
                if chunk and len(chunk) > 20:
                    contextualized = f"Документ: {metadata.get('file_name', 'unknown')}\n"
                    contextualized += f"Фрагмент {i+1}/{len(raw_chunks)}:\n{chunk}"
                    chunks.append(self._make_chunk(
                        contextualized, metadata, "Весь документ", i, len(raw_chunks)
                    ))

        # Фильтруем None и пустые чанки
        chunks = [c for c in chunks if c is not None and c.get('text') and len(c.get('text', '')) > 20]
        
        return chunks

    def _make_chunk(self, text: str, metadata: Dict, section: str, idx: int, total: int) -> Dict:
        if not text or len(text) < 10:
            return None
            
        chunk_id = f"{metadata.get('file_name', 'doc')}_chunk_{idx}_{hashlib.md5(text.encode()).hexdigest()[:8]}"
        return {
            'text': text,
            'metadata': {
                'doc_id': chunk_id,
                'doc_type': metadata.get('doc_type', 'document'),
                'chunk_index': idx,
                'total_chunks': total,
                'source_file': metadata.get('file_name', 'unknown'),
                'section': section,
                'protection_name': metadata.get('protection_name', ''),
                'equipment_name': metadata.get('equipment', ''),
                'timestamp': datetime.now().isoformat(),
                **metadata
            }
        }

    def _check_agent(self):
        if not self.agent:
            raise ValueError("Агент не инициализирован.")
        if not hasattr(self.agent, 'v_store') or self.agent.v_store is None:
            raise ValueError("VectorStore агента не инициализирован.")

    def _chunk_and_index(self, text: str, metadata: Dict[str, Any]) -> List[str]:
        """Разбивает текст на чанки и добавляет в векторную базу"""
        try:
            self._check_agent()
        except ValueError as e:
            print(f"❌ {e}")
            return []

        if not text or len(text.strip()) < 50:
            print("⚠️ Документ содержит мало текста или не распознан")
            return []

        chunks = self.chunk_document(text, metadata)
        if not chunks:
            print("⚠️ Не удалось создать чанки из документа")
            return []

        print(f"📊 Создано {len(chunks)} чанков")

        added_ids = []
        total_chunks = len(chunks)
        
        for i, chunk in enumerate(chunks):
            if chunk is None:
                continue
            try:
                doc_id = self.agent.v_store.add_document(chunk['text'], chunk['metadata'])
                if doc_id:
                    added_ids.append(doc_id)
                    if (i + 1) % 50 == 0:
                        print(f"  Прогресс: {i+1}/{total_chunks}")
            except Exception as e:
                print(f"⚠️ Ошибка при добавлении чанка {i}: {e}")
                continue

        return added_ids

    # ==================== УНИВЕРСАЛЬНЫЕ МЕТОДЫ ИМПОРТА ====================

    def import_pdf(self, pdf_path: str, agent=None) -> List[str]:
        if agent:
            self.agent = agent
        
        if not os.path.exists(pdf_path):
            print(f"❌ Файл не найден: {pdf_path}")
            return []

        try:
            print(f"📄 Обработка PDF: {pdf_path}")
            pdf_data = self.extract_text_from_pdf(pdf_path)
            
            if not pdf_data or not pdf_data.get('full_text'):
                print(f"⚠️ Не удалось извлечь текст из {pdf_path}")
                return []

            full_text = pdf_data['full_text']
            print(f"📝 Извлечено {len(full_text)} символов текста")

            metadata = self.extract_metadata_from_text(full_text)
            metadata.update(pdf_data['metadata'])
            
            added_ids = self._chunk_and_index(full_text, metadata)
            print(f"✅ Импортировано {len(added_ids)} чанков из {pdf_path}")
            return added_ids
        except Exception as e:
            print(f"❌ Ошибка при импорте PDF {pdf_path}: {e}")
            import traceback
            traceback.print_exc()
            return []

    def import_txt(self, txt_path: str, agent=None) -> List[str]:
        if agent:
            self.agent = agent
            
        if not os.path.exists(txt_path):
            print(f"❌ Файл не найден: {txt_path}")
            return []

        try:
            print(f"📄 Обработка TXT: {txt_path}")
            txt_data = self.extract_text_from_txt(txt_path)
            
            if not txt_data or not txt_data.get('full_text'):
                print(f"⚠️ Не удалось извлечь текст из {txt_path}")
                return []

            full_text = txt_data['full_text']
            print(f"📝 Извлечено {len(full_text)} символов текста")

            metadata = self.extract_metadata_from_text(full_text)
            metadata.update(txt_data['metadata'])
            metadata['doc_type'] = metadata.get('doc_type', 'text')
            
            added_ids = self._chunk_and_index(full_text, metadata)
            print(f"✅ Импортировано {len(added_ids)} чанков из {txt_path}")
            return added_ids
        except Exception as e:
            print(f"❌ Ошибка при импорте TXT {txt_path}: {e}")
            import traceback
            traceback.print_exc()
            return []

    def import_docx(self, docx_path: str, agent=None) -> List[str]:
        if agent:
            self.agent = agent
            
        if not os.path.exists(docx_path):
            print(f"❌ Файл не найден: {docx_path}")
            return []

        try:
            print(f"📄 Обработка DOCX: {docx_path}")
            docx_data = self.extract_text_from_docx(docx_path)
            
            if not docx_data or not docx_data.get('full_text'):
                print(f"⚠️ Не удалось извлечь текст из {docx_path}")
                return []

            full_text = docx_data['full_text']
            print(f"📝 Извлечено {len(full_text)} символов текста")

            metadata = self.extract_metadata_from_text(full_text)
            metadata.update(docx_data['metadata'])
            metadata['doc_type'] = metadata.get('doc_type', 'docx')
            
            added_ids = self._chunk_and_index(full_text, metadata)
            print(f"✅ Импортировано {len(added_ids)} чанков из {docx_path}")
            return added_ids
        except Exception as e:
            print(f"❌ Ошибка при импорте DOCX {docx_path}: {e}")
            import traceback
            traceback.print_exc()
            return []

    def import_file(self, file_path: str, agent=None) -> List[str]:
        """Универсальный метод импорта файла. Всегда возвращает список."""
        if agent:
            self.agent = agent

        if not os.path.exists(file_path):
            print(f"❌ Файл не найден: {file_path}")
            return []

        path = Path(file_path)
        ext = path.suffix.lower()
        
        try:
            if ext == '.pdf':
                return self.import_pdf(file_path)
            elif ext in ('.txt', '.text'):
                return self.import_txt(file_path)
            elif ext == '.docx':
                return self.import_docx(file_path)
            else:
                print(f"❌ Неподдерживаемый формат '{ext}'.")
                return []
        except Exception as e:
            print(f"❌ Ошибка при импорте {file_path}: {e}")
            import traceback
            traceback.print_exc()
            return []

    def import_folder(self, folder_path: str, pattern: str = "*", agent=None) -> Dict[str, List[str]]:
        if agent:
            self.agent = agent
            
        results = {}
        folder = Path(folder_path)
        
        if not folder.exists():
            print(f"❌ Папка не найдена: {folder_path}")
            return results

        if pattern == "*":
            files = []
            for ext in self.SUPPORTED_EXTENSIONS:
                files.extend(folder.glob(f"*{ext}"))
            files = list(dict.fromkeys(files))
        else:
            files = list(folder.glob(pattern))

        print(f"📁 Найдено {len(files)} файлов в {folder_path}")
        
        for file_path in files:
            if file_path.suffix.lower() not in self.SUPPORTED_EXTENSIONS:
                continue
            try:
                doc_ids = self.import_file(str(file_path))
                results[str(file_path)] = doc_ids if doc_ids is not None else []
            except Exception as e:
                print(f"❌ Ошибка при импорте {file_path}: {e}")
                results[str(file_path)] = []
        return results

    def set_agent(self, agent):
        """Обновление ссылки на агента"""
        self.agent = agent
        print("✅ Ссылка на агента обновлена в импортере")


# ============================================================
# STREAMLIT HELPER
# ============================================================

def import_uploaded_file(agent, uploaded_file, thesaurus_path=None):
    """Импорт загруженного файла в Streamlit. Всегда возвращает список."""
    import tempfile
    
    if agent is None:
        print("❌ Агент не инициализирован")
        return []
    
    if uploaded_file is None:
        print("❌ Файл не загружен")
        return []
    
    importer = PDFImporter(agent=agent, thesaurus_path=thesaurus_path)
    
    with tempfile.NamedTemporaryFile(delete=False, suffix=Path(uploaded_file.name).suffix) as tmp_file:
        tmp_file.write(uploaded_file.getvalue())
        tmp_path = tmp_file.name
    
    try:
        doc_ids = importer.import_file(tmp_path)
        return doc_ids if doc_ids is not None else []
    except Exception as e:
        print(f"❌ Ошибка при импорте: {e}")
        import traceback
        traceback.print_exc()
        return []
    finally:
        if os.path.exists(tmp_path):
            os.unlink(tmp_path)


# ============================================================
# УЛУЧШЕННЫЙ АГЕНТ ДЛЯ ИМПОРТА
# ============================================================

class EnhancedRelayAgent:
    def __init__(self, use_gpu=False, force_recreate=False, thesaurus_path=None):
        from agent import RelayAgent
        self.base_agent = RelayAgent(use_gpu=use_gpu, force_recreate=force_recreate)
        self.importer = PDFImporter(agent=self.base_agent, thesaurus_path=thesaurus_path)
        self.last_imports = []

    def import_pdf(self, pdf_path: str) -> List[str]:
        doc_ids = self.importer.import_pdf(pdf_path, agent=self.base_agent)
        if doc_ids:
            self.last_imports.extend(doc_ids)
        return doc_ids or []

    def import_txt(self, txt_path: str) -> List[str]:
        doc_ids = self.importer.import_txt(txt_path, agent=self.base_agent)
        if doc_ids:
            self.last_imports.extend(doc_ids)
        return doc_ids or []

    def import_docx(self, docx_path: str) -> List[str]:
        doc_ids = self.importer.import_docx(docx_path, agent=self.base_agent)
        if doc_ids:
            self.last_imports.extend(doc_ids)
        return doc_ids or []

    def import_file(self, file_path: str) -> List[str]:
        doc_ids = self.importer.import_file(file_path, agent=self.base_agent)
        if doc_ids:
            self.last_imports.extend(doc_ids)
        return doc_ids or []

    def import_pdfs_from_folder(self, folder_path: str) -> Dict[str, List[str]]:
        results = self.importer.import_folder(folder_path, pattern="*.pdf", agent=self.base_agent)
        for doc_ids in results.values():
            if doc_ids:
                self.last_imports.extend(doc_ids)
        return results

    def import_folder(self, folder_path: str) -> Dict[str, List[str]]:
        results = self.importer.import_folder(folder_path, agent=self.base_agent)
        for doc_ids in results.values():
            if doc_ids:
                self.last_imports.extend(doc_ids)
        return results

    def ask(self, question: str, top_k=5):
        return self.base_agent.ask(question, top_k=top_k)

    def close(self):
        if hasattr(self, 'base_agent'):
            self.base_agent.close()


if __name__ == "__main__":
    print("=" * 60)
    print("🧪 Тестирование PDFImporter")
    print("=" * 60)
    
    test_file = "bibl_rza.pdf"
    if os.path.exists(test_file):
        importer = PDFImporter(chunk_size=800, chunk_overlap=100)
        result = importer.import_file(test_file)
        print(f"\n✅ Результат: {len(result) if result else 0} чанков")
        print(f"Тип результата: {type(result)}")
        if result:
            print(f"Первый чанк: {result[0][:50]}...")
    else:
        print(f"⚠️ Файл {test_file} не найден")