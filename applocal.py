# streamlit_app.py
import streamlit as st
import tempfile
import os
from pathlib import Path
from agent import RelayAgent
from pdf_importer import PDFImporter, import_uploaded_file
import time

# Настройка страницы
st.set_page_config(
    page_title="🤖 Эксперт по РЗА",
    page_icon="⚡",
    layout="wide"
)

st.title("⚡ Эксперт по релейной защите и автоматике")
st.caption("Задайте вопрос по РЗА или загрузите документацию (PDF, TXT, DOCX)")

# Инициализация состояния
if 'agent' not in st.session_state:
    st.session_state.agent = None
if 'messages' not in st.session_state:
    st.session_state.messages = []
if 'sources' not in st.session_state:
    st.session_state.sources = []

# ==================== БОКОВАЯ ПАНЕЛЬ ====================
with st.sidebar:
    st.header("⚙️ Настройки")

    use_gpu = st.checkbox("Использовать GPU", value=False,
                          help="Требуется NVIDIA GPU с CUDA")

    st.divider()

    # === ИНИЦИАЛИЗАЦИЯ ===
    st.subheader("🚀 Агент")

    if st.session_state.agent is None:
        st.info("Агент не инициализирован. Нажмите кнопку ниже.")

        if st.button("🚀 Инициализировать агента", use_container_width=True, type="primary"):
            with st.spinner("Загрузка моделей... Это может занять 1-2 минуты"):
                st.session_state.agent = RelayAgent(
                    use_gpu=use_gpu,
                    force_recreate=False  # ← Никогда не пересоздаём при обычном старте
                )
                st.session_state.messages = []
                st.session_state.sources = []
            st.success("✅ Агент готов к работе!")
            time.sleep(0.5)
            st.rerun()
    else:
        st.success("✅ Агент активен")

        col1, col2 = st.columns(2)
        with col1:
            if st.button("🔄 Перезапустить", use_container_width=True,
                         help="Перезагружает агента, сохраняя базу"):
                with st.spinner("Перезапуск..."):
                    st.session_state.agent.close()
                    st.session_state.agent = RelayAgent(
                        use_gpu=use_gpu,
                        force_recreate=False
                    )
                st.success("Перезапущено!")
                time.sleep(0.5)
                st.rerun()

        with col2:
            if st.button("🗑️ Удалить базу", use_container_width=True,
                         help="⚠️ Стирает ВСЕ документы и начинает с чистого листа"):
                st.session_state.show_delete_confirm = True
                st.rerun()

        # Подтверждение удаления
        # В боковой панели, раздел удаления базы:
        if st.session_state.get('show_delete_confirm', False):
            st.error("⚠️ ВНИМАНИЕ: Все импортированные документы будут безвозвратно удалены!")
            c1, c2 = st.columns(2)
            with c1:
                if st.button("✅ Да, удалить всё", use_container_width=True):
                    with st.spinner("Удаление базы..."):
                        # Закрываем старого агента
                        if st.session_state.agent:
                            try:
                                st.session_state.agent.close()
                            except:
                                pass
                        
                        # Создаем нового агента с force_recreate=True
                        st.session_state.agent = RelayAgent(
                            use_gpu=use_gpu,
                            force_recreate=True  # ← Только здесь!
                        )
                        
                        # Обновляем импортер в агенте (если есть)
                        if hasattr(st.session_state.agent, 'importer'):
                            st.session_state.agent.importer.set_agent(st.session_state.agent)
                        
                        # Очищаем историю
                        st.session_state.messages = []
                        st.session_state.sources = []
                        st.session_state.show_delete_confirm = False
                        
                        # Проверяем, что база создалась
                        if st.session_state.agent.v_store:
                            print("✅ База успешно пересоздана")
                        else:
                            st.error("❌ Ошибка при создании базы данных")
                        
                    st.success("База очищена. Начните импорт заново.")
                    time.sleep(1)
                    st.rerun()
            with c2:
                if st.button("❌ Отмена", use_container_width=True):
                    st.session_state.show_delete_confirm = False
                    st.rerun()

    st.divider()

    # === ЗАГРУЗКА ДОКУМЕНТОВ ===
    st.header("📄 Загрузка документов")

    uploaded_files = st.file_uploader(
        "Выберите файлы",
        type=['pdf', 'txt', 'docx'],
        accept_multiple_files=True,
        help="Поддерживаются PDF, TXT, DOCX"
    )

    if uploaded_files and st.session_state.agent:
        if st.button("📥 Импортировать", use_container_width=True, type="primary"):
            importer = PDFImporter(agent=st.session_state.agent)
            total_chunks = 0
            errors = []

            progress_bar = st.progress(0)
            status_text = st.empty()

            for i, uploaded_file in enumerate(uploaded_files):
                status_text.text(f"Обработка: {uploaded_file.name}")

                with tempfile.NamedTemporaryFile(
                    delete=False,
                    suffix=Path(uploaded_file.name).suffix
                ) as tmp_file:
                    tmp_file.write(uploaded_file.getvalue())
                    tmp_path = tmp_file.name

                try:
                    doc_ids = importer.import_file(tmp_path)
                    total_chunks += len(doc_ids)
                except ImportError as e:
                    errors.append(f"{uploaded_file.name}: {e}")
                except Exception as e:
                    errors.append(f"{uploaded_file.name}: {e}")
                finally:
                    os.unlink(tmp_path)

                progress_bar.progress((i + 1) / len(uploaded_files))

            if errors:
                for err in errors:
                    st.error(f"❌ {err}")

            if total_chunks > 0:
                status_text.text(f"✅ Импортировано {total_chunks} фрагментов")
                st.success(f"Готово! {total_chunks} чанков добавлено в базу.")
            elif not errors:
                status_text.text("⚠️ В документах не найден текст для импорта")

            time.sleep(1.5)
            st.rerun()
    elif uploaded_files and not st.session_state.agent:
        st.warning("Сначала инициализируйте агента ☝️")

    st.divider()

    # === СТАТИСТИКА — читаем реальное количество из базы ===
    st.header("📊 Статистика")

    if st.session_state.agent:
        # ✅ Читаем реальное количество из векторного хранилища
        doc_count = st.session_state.agent.v_store.get_doc_count()
        st.metric("Фрагментов в базе", doc_count)
        st.metric("Сообщений в чате", len(st.session_state.messages))
    else:
        st.metric("Фрагментов в базе", 0)
        st.metric("Сообщений в чате", 0)

    if st.button("🗑️ Очистить историю чата", use_container_width=True):
        st.session_state.messages = []
        st.session_state.sources = []
        st.success("История очищена")
        time.sleep(0.5)
        st.rerun()

# ==================== ОСНОВНАЯ ОБЛАСТЬ ====================
col1, col2 = st.columns([2, 1])

with col1:
    st.header("💬 Чат")

    for msg in st.session_state.messages:
        with st.chat_message(msg['role']):
            st.markdown(msg['content'])
            if msg.get('sources'):
                with st.expander(f"📚 Источники ({len(msg['sources'])})"):
                    for src in msg['sources']:
                        st.write(f"**{src['rank']}.** [Score: {src['score']:.3f}]")
                        st.write(f"📄 {src.get('file', 'N/A')}")
                        st.write(f"🔧 {src.get('equipment', 'N/A')} / {src.get('protection', 'N/A')}")
                        st.caption(f"_{src.get('text_preview', '')[:200]}..._")
                        st.divider()

    if prompt := st.chat_input("Задайте вопрос по РЗА..."):
        if not st.session_state.agent:
            st.warning("Сначала инициализируйте агента в боковой панели ☝️")
        else:
            st.session_state.messages.append({
                'role': 'user',
                'content': prompt
            })

            with st.chat_message("user"):
                st.markdown(prompt)

            with st.chat_message("assistant"):
                with st.spinner("Думаю..."):
                    try:
                        answer, sources = st.session_state.agent.ask(
                            prompt,
                            top_k=5,
                            max_new_tokens=512
                        )
                        st.markdown(answer)

                        if sources:
                            with st.expander(f"📚 Источники ({len(sources)})"):
                                for src in sources[:5]:
                                    st.write(f"**{src['rank']}.** [Score: {src['score']:.3f}]")
                                    st.write(f"📄 {src.get('file', 'N/A')}")
                                    st.write(f"🔧 {src.get('equipment', 'N/A')} / {src.get('protection', 'N/A')}")
                                    st.caption(f"_{src.get('text_preview', '')[:200]}..._")
                                    st.divider()

                        st.session_state.messages.append({
                            'role': 'assistant',
                            'content': answer,
                            'sources': sources
                        })
                    except Exception as e:
                        st.error(f"Ошибка: {e}")

with col2:
    st.header("🔍 Быстрые вопросы")

    quick_questions = [
        "Какие виды релейной защиты существуют?",
        "Что такое максимальная токовая защита?",
        "Как работает дифференциальная защита?",
        "Какие уставки указаны в документации?",
        "Опишите основные принципы РЗА",
    ]

    for q in quick_questions:
        if st.button(q, use_container_width=True):
            if not st.session_state.agent:
                st.warning("Сначала инициализируйте агента")
            else:
                st.session_state.messages.append({
                    'role': 'user',
                    'content': q
                })
                with st.spinner("Думаю..."):
                    answer, sources = st.session_state.agent.ask(q, top_k=5)
                    st.session_state.messages.append({
                        'role': 'assistant',
                        'content': answer,
                        'sources': sources
                    })
                st.rerun()