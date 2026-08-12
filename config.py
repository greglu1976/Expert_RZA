# config.py
import os
from pathlib import Path

class Config:
    # Пути
    BASE_DIR = Path(__file__).parent
    DATA_DIR = BASE_DIR / "data"
    ZVEC_DATA_DIR = BASE_DIR / "zvec_data"
    CACHE_DIR = BASE_DIR / "cache"
    
    # Neo4j
    NEO4J_URI = os.getenv("NEO4J_URI", "bolt://localhost:7687")
    NEO4J_USER = os.getenv("NEO4J_USER", "neo4j")
    NEO4J_PASSWORD = os.getenv("NEO4J_PASSWORD", "Admin1976")
    
    # Модели
    LLM_MODEL = "Qwen/Qwen2.5-0.5B-Instruct"  #Qwen/Qwen2.5-1.5B-Instruct
    EMBEDDING_MODEL = "intfloat/multilingual-e5-small"
    
    # Настройки поиска
    DEFAULT_TOP_K = 5
    DEFAULT_MAX_TOKENS = 512
    
    # Настройки chunking
    CHUNK_SIZE = 800
    CHUNK_OVERLAP = 100
    
    # Создаем директории
    for dir_path in [DATA_DIR, ZVEC_DATA_DIR, CACHE_DIR]:
        dir_path.mkdir(parents=True, exist_ok=True)