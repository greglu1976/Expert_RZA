from neo4j import GraphDatabase

URI = "bolt://localhost:7687"
USER = "neo4j"
PASSWORD = "Admin1976"

class RelayProtectionGraph:
    def __init__(self, uri, user, password):
        self.driver = GraphDatabase.driver(uri, auth=(user, password))
    
    def close(self):
        self.driver.close()
    
    def create_constraints(self):
        """Создание ограничений для уникальности узлов"""
        with self.driver.session() as session:
            constraints = [
                "CREATE CONSTRAINT IF NOT EXISTS FOR (e:Equipment) REQUIRE e.name IS UNIQUE",
                "CREATE CONSTRAINT IF NOT EXISTS FOR (p:Protection) REQUIRE p.name IS UNIQUE",
                "CREATE CONSTRAINT IF NOT EXISTS FOR (b:Breaker) REQUIRE b.name IS UNIQUE",
                "CREATE CONSTRAINT IF NOT EXISTS FOR (t:Transformer) REQUIRE t.name IS UNIQUE",
                "CREATE CONSTRAINT IF NOT EXISTS FOR (l:Line) REQUIRE l.name IS UNIQUE",
            ]
            for constraint in constraints:
                try:
                    session.run(constraint)
                    print(f"✅ Создано ограничение: {constraint}")
                except Exception as e:
                    print(f"⚠️ Ошибка при создании ограничения: {e}")
    
    def add_equipment(self, equipment_data):
        """Добавление оборудования в граф"""
        with self.driver.session() as session:
            # Определяем тип узла
            node_type = equipment_data.get('type', 'Equipment')
            # Создаем запрос
            query = f"""
            CREATE (e:{node_type} {{
                name: $name,
                voltage: $voltage,
                capacity: $capacity,
                description: $description
            }})
            RETURN e
            """
            result = session.run(
                query,
                name=equipment_data['name'],
                voltage=equipment_data.get('voltage'),
                capacity=equipment_data.get('capacity'),
                description=equipment_data.get('description', '')
            )
            return result.single()[0]
    
    def add_protection(self, protection_data):
        """Добавление защиты в граф"""
        with self.driver.session() as session:
            query = """
            CREATE (p:Protection {
                name: $name,
                type: $type,
                current_setting: $current_setting,
                time_delay: $time_delay,
                description: $description
            })
            RETURN p
            """
            result = session.run(
                query,
                name=protection_data['name'],
                type=protection_data['type'],
                current_setting=protection_data.get('current_setting'),
                time_delay=protection_data.get('time_delay'),
                description=protection_data.get('description', '')
            )
            return result.single()[0]
    
    def create_relation(self, from_name, to_name, relation_type, from_label='Protection', to_label='Equipment'):
        """Создание связи между двумя узлами"""
        with self.driver.session() as session:
            query = f"""
            MATCH (a:{from_label} {{name: $from_name}})
            MATCH (b:{to_label} {{name: $to_name}})
            CREATE (a)-[:{relation_type}]->(b)
            RETURN a, b
            """
            result = session.run(
                query,
                from_name=from_name,
                to_name=to_name
            )
            return result.single()

# Пример использования
if __name__ == "__main__":
    graph = RelayProtectionGraph(URI, USER, PASSWORD)
    
    try:
        # Создаем ограничения
        graph.create_constraints()
        
        # Добавляем оборудование
        equipment_list = [
            {
                'name': 'Трансформатор Т-1',
                'type': 'Transformer',
                'voltage': 110,
                'capacity': 25,
                'description': 'Главный понижающий трансформатор 110/10 кВ'
            },
            {
                'name': 'Трансформатор Т-2',
                'type': 'Transformer',
                'voltage': 110,
                'capacity': 40,
                'description': 'Резервный трансформатор 110/10 кВ'
            },
            {
                'name': 'Линия Л-1',
                'type': 'Line',
                'voltage': 10,
                'capacity': 15,
                'description': 'Воздушная линия 10 кВ, длина 5 км'
            }
        ]
        
        for eq in equipment_list:
            graph.add_equipment(eq)
            print(f"✅ Добавлено оборудование: {eq['name']}")
        
        # Добавляем защиты
        protections = [
            {
                'name': 'МТЗ-Л1',
                'type': 'Максимальная токовая защита',
                'current_setting': 1200,
                'time_delay': 0.5,
                'description': 'Защита линии Л-1'
            },
            {
                'name': 'ДЗТ-Т1',
                'type': 'Дифференциальная защита',
                'current_setting': 800,
                'time_delay': 0.0,
                'description': 'Защита трансформатора Т-1'
            }
        ]
        
        for prot in protections:
            graph.add_protection(prot)
            print(f"✅ Добавлена защита: {prot['name']}")
        
        # Создаем связи
        relations = [
            ('МТЗ-Л1', 'Линия Л-1', 'PROTECTS'),
            ('ДЗТ-Т1', 'Трансформатор Т-1', 'PROTECTS'),
            ('Трансформатор Т-1', 'Линия Л-1', 'CONNECTED_TO')
        ]
        
        for from_name, to_name, rel_type in relations:
            graph.create_relation(from_name, to_name, rel_type)
            print(f"✅ Создана связь: {from_name} -[:{rel_type}]-> {to_name}")
        
        print("\n🎉 Граф знаний успешно создан!")
        
    except Exception as e:
        print(f"❌ Ошибка: {e}")
    finally:
        graph.close()