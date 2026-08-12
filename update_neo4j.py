import json
from neo4j import GraphDatabase

class Neo4jUpdater:
    def __init__(self, uri, user, password):
        self.driver = GraphDatabase.driver(uri, auth=(user, password))

    def close(self):
        self.driver.close()

    def load_from_json(self, json_path, batch_size=500):
        with open(json_path, 'r', encoding='utf-8') as f:
            data = json.load(f)

        nodes = [item for item in data if item['type'] == 'node']
        rels = [item for item in data if item['type'] == 'relationship']

        print(f"📦 Загрузка: {len(nodes)} узлов, {len(rels)} связей")

        # Импорт узлов батчами
        for i in range(0, len(nodes), batch_size):
            batch = nodes[i:i+batch_size]
            self._merge_nodes(batch)
            print(f"  ✅ Узлы: {min(i+batch_size, len(nodes))}/{len(nodes)}")

        # Импорт связей батчами
        for i in range(0, len(rels), batch_size):
            batch = rels[i:i+batch_size]
            self._merge_relationships(batch)
            print(f"  ✅ Связи: {min(i+batch_size, len(rels))}/{len(rels)}")

    def _merge_nodes(self, batch):
        """Группирует узлы по labels+merge_key для эффективного UNWIND"""
        groups = {}
        for node in batch:
            key = (tuple(sorted(node['labels'])), node.get('merge_key', 'id'))
            groups.setdefault(key, []).append(node)

        with self.driver.session() as session:
            for (labels, merge_key), items in groups.items():
                labels_str = ":".join(labels)
                props_list = [{**item['properties'], '_merge_val': item['properties'].get(merge_key)} 
                              for item in items]
                
                query = f"""
                UNWIND $props AS p
                MERGE (n:{labels_str} {{{merge_key}: p._merge_val}})
                SET n += p
                REMOVE n._merge_val
                """
                session.run(query, props=props_list)

    def _merge_relationships(self, batch):
        with self.driver.session() as session:
            for rel in batch:
                start = rel['start_node']
                end = rel['end_node']
                
                query = f"""
                MATCH (a:{':'.join(start['labels'])} {{{start['key']}: $start_val}})
                MATCH (b:{':'.join(end['labels'])} {{{end['key']}: $end_val}})
                MERGE (a)-[r:{rel['rel_type']}]->(b)
                SET r += $props
                """
                session.run(
                    query,
                    start_val=start['value'],
                    end_val=end['value'],
                    props=rel.get('properties', {})
                )

# === Использование ===
if __name__ == "__main__":
    updater = Neo4jUpdater("bolt://localhost:7687", "neo4j", "Admin1976")
    try:
        updater.load_from_json("neo4j_import_payload.json")
    finally:
        updater.close()