# api_server.py
import os
import tempfile
import shutil
from fastapi import FastAPI, UploadFile, File, Form, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pathlib import Path
from agent import RelayAgent
from pdf_importer import PDFImporter

app = FastAPI(title="РЗА Эксперт API", version="1.0")

# Разрешаем запросы со всех компьютеров в сети
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"], 
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Глобальная переменная для агента (загружается один раз при старте)
agent_instance = None
importer_instance = None

@app.on_event("startup")
def startup_event():
    """Инициализация тяжелых моделей при запуске сервера"""
    global agent_instance, importer_instance
    print("🚀 Запуск сервера... Инициализация моделей (это займет около минуты)...")
    try:
        agent_instance = RelayAgent(use_gpu=False, force_recreate=False)
        importer_instance = PDFImporter(agent=agent_instance)
        print("✅ Модели загружены! Сервер готов к работе.")
    except Exception as e:
        print(f"❌ Ошибка инициализации: {e}")
        agent_instance = None

@app.get("/status")
def get_status():
    """Проверка живости сервера и статуса загрузки"""
    if agent_instance is None:
        return {"status": "loading", "message": "Модели еще загружаются..."}
    return {
        "status": "ready", 
        "message": "Сервер готов",
        "docs_in_db": agent_instance.v_store.get_doc_count()
    }

@app.post("/ask")
def ask_question(question: str = Form(...)):
    """Обработка вопроса к агенту"""
    if not agent_instance:
        raise HTTPException(status_code=503, detail="Сервер еще загружается")
    
    try:
        answer, sources = agent_instance.ask(question, top_k=5)
        return {"answer": answer, "sources": sources}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/upload")
def upload_file(file: UploadFile = File(...)):
    """Загрузка и обработка PDF/TXT/DOCX файлов"""
    if not agent_instance or not importer_instance:
        raise HTTPException(status_code=503, detail="Сервер еще загружается")
    
    # Проверяем расширение
    ext = Path(file.filename).suffix.lower()
    if ext not in ['.pdf', '.txt', '.text', '.docx']:
        raise HTTPException(status_code=400, detail="Неподдерживаемый формат файла")

    tmp_path = None
    try:
        # Сохраняем временный файл
        with tempfile.NamedTemporaryFile(delete=False, suffix=ext) as tmp_file:
            shutil.copyfileobj(file.file, tmp_file)
            tmp_path = tmp_file.name

        # Импортируем в базу
        doc_ids = importer_instance.import_file(tmp_path)
        count = len(doc_ids) if doc_ids else 0
        
        return {
            "filename": file.filename,
            "chunks_added": count,
            "total_in_db": agent_instance.v_store.get_doc_count()
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Ошибка обработки файла: {str(e)}")
    finally:
        # Удаляем временный файл
        if tmp_path and os.path.exists(tmp_path):
            os.unlink(tmp_path)

@app.post("/reset_db")
def reset_database():
    """Полная очистка базы данных"""
    global agent_instance, importer_instance
    try:
        if agent_instance:
            agent_instance.close()
        agent_instance = RelayAgent(use_gpu=False, force_recreate=True)
        importer_instance = PDFImporter(agent=agent_instance)
        return {"status": "success", "message": "База данных успешно очищена"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

if __name__ == "__main__":
    import uvicorn
    # 0.0.0.0 ОЧЕНЬ ВАЖНО - чтобы был доступ из локальной сети, а не только с localhost
    uvicorn.run(app, host="0.0.0.0", port=8000)