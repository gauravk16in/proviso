from pathlib import Path
from neo4j import GraphDatabase

token = Path(".hydradb/auth-token").read_text().strip()

driver = GraphDatabase.driver(
    "bolt://127.0.0.1:7687",
    auth=("neo4j", token)
)

driver.verify_connectivity()

print("Connected to HydraDB!")
with driver.session(database="default") as session:
    session.run("""
        MERGE (a:Clause {
            id: 900001,
            text: 'Disclosure is prohibited'
        })-[:HAS_EXCEPTION]->(b:Clause {
            id: 900002,
            text: 'Disclosure required by law is permitted'
        })
    """).consume()

    print("Graph created!")

driver.close()