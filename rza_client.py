# app.py (КЛИЕНТСКАЯ ВЕРСИЯ)
import streamlit as st
import requests
import time

# ==================== НАСТРОЙКИ СЕТИ ====================
# Впишите сюда IP-адрес компьютера, где запущен api_server.py
# Если запускаете на этом же ПК, оставьте localhost
SERVER_URL = "http://192.168.11.42:8000"  # <--- ЗАМЕНИТЕ НА IP СЕРВЕРА!
# ========================================================

st.set_page_config(page_title="🤖 Эксперт по РЗА", page_icon="⚡", layout="wide")
st.title("⚡ Эксперт по релейной защите и автоматике (Сетевая версия)")

if 'messages' not in st.session_state:
    st.session_state.messages = []

# Проверка связи с сервером
@st.cache_data(ttl=10)
def check_server_status():
    try:
        res = requests.get(f"{SERVER_URL}/status", timeout=2)
        return res.json()
    except:
        return {"status": "offline"}

status = check_server_status()

if status.get("status") == "offline":
    st.error(f"❌ Не удается подключиться к серверу: {SERVER_URL}\nУбедитесь, что `api_server.py` запущен.")
    st.stop()
elif status.get("status") == "loading":
    st.warning("⏳ Сервер запущен, но модели еще загружаются... Подождите.")
    st.stop()
else:
    st.success(f"✅ Подключено к серверу. Документов в базе: {status.get('docs_in_db', 0)}")

# ==================== БОКОВАЯ ПАНЕЛЬ ====================
with st.sidebar:
    st.header("⚙️ Управление")
    
    st.divider()
    st.subheader("📄 Загрузка документов")
    uploaded_files = st.file_uploader("Выберите файлы", type=['pdf', 'txt', 'docx'], accept_multiple_files=True)
    
    if uploaded_files and st.button("📥 Импортировать на сервер", use_container_width=True, type="primary"):
        progress_bar = st.progress(0)
        for i, file in enumerate(uploaded_files):
            with st.spinner(f"Загрузка {file.name} на сервер..."):
                try:
                    files = {"file": (file.name, file.getvalue(), file.type)}
                    res = requests.post(f"{SERVER_URL}/upload", files=files)
                    if res.status_code == 200:
                        data = res.json()
                        st.success(f"✅ {file.name}: +{data['chunks_added']} чанков (Всего: {data['total_in_db']})")
                    else:
                        st.error(f"❌ {file.name}: {res.json()['detail']}")
                except Exception as e:
                    st.error(f"❌ Ошибка связи: {e}")
            progress_bar.progress((i + 1) / len(uploaded_files))
        time.sleep(1)
        st.rerun()

    st.divider()
    if st.button("🗑️ Очистить базу данных на сервере", use_container_width=True):
        if st.session_state.get('confirm_delete'):
            res = requests.post(f"{SERVER_URL}/reset_db")
            if res.status_code == 200:
                st.success("База на сервере очищена!")
                st.session_state.confirm_delete = False
                time.sleep(1)
                st.rerun()
        else:
            st.session_state.confirm_delete = True
            st.error("Нажмите еще раз для подтверждения УДАЛЕНИЯ ВСЕЙ БАЗЫ!")

    st.divider()
    if st.button("🗑️ Очистить историю чата", use_container_width=True):
        st.session_state.messages = []
        st.rerun()

# ==================== ОСНОВНАЯ ОБЛАСТЬ (ЧАТ) ====================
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
                        st.caption(f"_{src.get('text_preview', '')[:150]}..._")

    if prompt := st.chat_input("Задайте вопрос по РЗА..."):
        st.session_state.messages.append({"role": "user", "content": prompt})
        with st.chat_message("user"):
            st.markdown(prompt)

        with st.chat_message("assistant"):
            with st.spinner("Думаю (обработка на сервере)..."):
                try:
                    # Отправляем вопрос на сервер
                    res = requests.post(f"{SERVER_URL}/ask", data={"question": prompt})
                    res.raise_for_status()
                    data = res.json()
                    
                    answer = data["answer"]
                    raw_sources = data.get("sources", [])
                    
                    st.markdown(answer)
                    
                    # Форматируем источники для отображения
                    display_sources = []
                    for i, src in enumerate(raw_sources, 1):
                        meta = src.get('metadata', {})
                        display_sources.append({
                            'rank': i,
                            'score': src.get('score', 0),
                            'text_preview': src.get('text', '')[:200],
                            'file': meta.get('file_name', meta.get('source_file', 'N/A')),
                            'equipment': meta.get('equipment_name', 'N/A'),
                            'protection': meta.get('protection_name', 'N/A'),
                        })
                    
                    if display_sources:
                        with st.expander(f"📚 Источники ({len(display_sources)})"):
                            for src in display_sources:
                                st.write(f"**{src['rank']}.** [Score: {src['score']:.3f}]")
                                st.write(f"📄 {src['file']}")
                                st.write(f"🔧 {src['equipment']} / {src['protection']}")
                                st.caption(f"_{src['text_preview']}..._")

                    st.session_state.messages.append({
                        'role': 'assistant',
                        'content': answer,
                        'sources': display_sources
                    })
                except requests.exceptions.RequestException as e:
                    st.error(f"Ошибка связи с сервером: {e}")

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
            st.session_state.messages.append({'role': 'user', 'content': q})
            # В Streamlit нельзя программно нажать chat_input, 
            # поэтому просто добавляем в историю и обновляем
            with st.spinner("Думаю..."):
                try:
                    res = requests.post(f"{SERVER_URL}/ask", data={"question": q})
                    data = res.json()
                    st.session_state.messages.append({
                        'role': 'assistant', 
                        'content': data["answer"], 
                        'sources': data.get("sources", [])
                    })
                except Exception as e:
                    st.session_state.messages.append({'role': 'assistant', 'content': f"Ошибка: {e}"})
            st.rerun()