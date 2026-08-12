# import_cli.py
#!/usr/bin/env python
import argparse
from pathlib import Path
from pdf_importer import EnhancedRelayAgent
from config import Config

def main():
    parser = argparse.ArgumentParser(description='Импорт PDF документов РЗА')
    parser.add_argument('path', help='Путь к PDF файлу или папке')
    parser.add_argument('--gpu', action='store_true', help='Использовать GPU')
    parser.add_argument('--recreate', action='store_true', help='Пересоздать базу')
    
    args = parser.parse_args()
    
    print("🚀 Инициализация агента...")
    agent = EnhancedRelayAgent(use_gpu=args.gpu, force_recreate=args.recreate)
    
    path = Path(args.path)
    
    if path.is_file() and path.suffix == '.pdf':
        print(f"📄 Импорт файла: {path}")
        doc_ids = agent.import_pdf(str(path))
        print(f"✅ Импортировано {len(doc_ids)} чанков")
    
    elif path.is_dir():
        print(f"📁 Импорт всех PDF из папки: {path}")
        results = agent.import_pdfs_from_folder(str(path))
        total = sum(len(ids) for ids in results.values())
        print(f"✅ Импортировано {total} чанков из {len(results)} файлов")
        
        # Показываем детали
        for file_path, doc_ids in results.items():
            print(f"  - {Path(file_path).name}: {len(doc_ids)} чанков")
    
    else:
        print(f"❌ Неверный путь: {path}")

if __name__ == "__main__":
    main()