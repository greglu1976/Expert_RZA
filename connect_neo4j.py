from neo4j import GraphDatabase

# Настройки подключения
URI = "bolt://localhost:7687"
USER = "neo4j"
PASSWORD = "Admin1976"  # или ваш пароль

class Neo4jConnection:
    def __init__(self, uri, user, password):
        self.driver = GraphDatabase.driver(uri, auth=(user, password))
    
    def close(self):
        self.driver.close()
    
    def test_connection(self):
        with self.driver.session() as session:
            result = session.run("RETURN 'Connected to Neo4j!' AS message")
            return result.single()[0]

# Проверка подключения
if __name__ == "__main__":
    conn = Neo4jConnection(URI, USER, PASSWORD)
    try:
        print(conn.test_connection())
        print("✅ Подключение к Neo4j успешно!")
    except Exception as e:
        print(f"❌ Ошибка подключения: {e}")
    finally:
        conn.close()