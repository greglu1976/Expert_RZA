# document_importer.py
import os
import json
import PyPDF2
from docx import Document
from pathlib import Path

class DocumentImporter:
    def __init__(self, agent):
        self.agent = agent
    
    def import_folder(self, folder_path):
        """Импорт всех документов из папки"""
        docs = []
        for file_path in Path(folder_path).glob('*'):
            if file_path.suffix == '.pdf':
                docs.extend(self._import_pdf(file_path))
            elif file_path.suffix == '.docx':
                docs.extend(self._import_docx(file_path))
            elif file_path.suffix == '.txt':
                docs.extend(self._import_txt(file_path))
        
        for doc in docs:
            self.agent.add_documents([doc])
    
    def _import_pdf(self, path):
        reader = PyPDF2.PdfReader(path)
        text = ''.join([page.extract_text() for page in reader.pages])
        return [self._create_doc(text, {'file_name': path.name, 'type': 'pdf'})]