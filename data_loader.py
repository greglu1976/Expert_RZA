# data_loader.py - загрузка структурированных данных
class RelayDataLoader:
    def load_protections_from_csv(self, csv_path):
        """Загрузка уставок из CSV"""
        import pandas as pd
        df = pd.read_csv(csv_path)
        for _, row in df.iterrows():
            doc = {
                'text': f"{row['name']}: {row['type']}. Уставка: {row['setting']}, Время: {row['time']}с",
                'metadata': {
                    'doc_id': row['id'],
                    'doc_type': 'setting',
                    'equipment_name': row['equipment'],
                    'protection_name': row['name']
                }
            }
            self.agent.add_documents([doc])