import logging
from itertools import groupby

from neo4j import Session

from utils.models import GraphData

logger = logging.getLogger(__name__)

BATCH_SIZE = 500

_LABEL_KEY_MAP = {
    "Project": "id",
    "PythonFile": "id",
    "Module": "id",
    "Class": "fqn",
    "Function": "id",
    "Import": "id",
    "Decorator": "id",
    "ExternalCall": "id",
}

_NODE_LABEL_ORDER = [
    "Project",
    "PythonFile",
    "Module",
    "Class",
    "Function",
    "Import",
    "Decorator",
    "ExternalCall",
]


class Neo4jLoader:
    def __init__(self, session: Session, batch_size: int = BATCH_SIZE):
        self._session = session
        self._batch_size = batch_size

    def create_constraints_and_indexes(self) -> None:
        statements = [
            "CREATE CONSTRAINT python_project_id IF NOT EXISTS FOR (p:Project) REQUIRE p.id IS UNIQUE",
            "CREATE CONSTRAINT python_file_id IF NOT EXISTS FOR (f:PythonFile) REQUIRE f.id IS UNIQUE",
            "CREATE CONSTRAINT python_module_id IF NOT EXISTS FOR (m:Module) REQUIRE m.id IS UNIQUE",
            "CREATE CONSTRAINT python_class_fqn IF NOT EXISTS FOR (c:Class) REQUIRE c.fqn IS UNIQUE",
            "CREATE CONSTRAINT python_function_id IF NOT EXISTS FOR (f:Function) REQUIRE f.id IS UNIQUE",
            "CREATE CONSTRAINT python_import_id IF NOT EXISTS FOR (i:Import) REQUIRE i.id IS UNIQUE",
            "CREATE CONSTRAINT python_decorator_id IF NOT EXISTS FOR (d:Decorator) REQUIRE d.id IS UNIQUE",
            "CREATE CONSTRAINT python_external_call_id IF NOT EXISTS FOR (e:ExternalCall) REQUIRE e.id IS UNIQUE",
            "CREATE INDEX python_function_name IF NOT EXISTS FOR (f:Function) ON (f.name)",
            "CREATE INDEX python_class_name IF NOT EXISTS FOR (c:Class) ON (c.name)",
            "CREATE INDEX python_module_name IF NOT EXISTS FOR (m:Module) ON (m.moduleName)",
            "CREATE INDEX python_function_complexity IF NOT EXISTS FOR (f:Function) ON (f.cyclomaticComplexity)",
        ]
        for statement in statements:
            try:
                self._session.run(statement).consume()
            except Exception as exc:
                logger.warning("제약/인덱스 생성 실패: %s - %s", statement[:80], exc)

    def load_nodes_and_edges(self, graph: GraphData) -> None:
        self.load_nodes(graph.nodes)
        self.load_edges(graph.edges)

    def load_nodes(self, nodes: list[dict]) -> None:
        groups: dict[str, list[dict]] = {}
        for node in self._dedupe_nodes(nodes):
            groups.setdefault(node["label"], []).append(node)

        for label in _NODE_LABEL_ORDER:
            if label in groups:
                self._load_label_nodes(label, groups.pop(label))
        for label, label_nodes in groups.items():
            self._load_label_nodes(label, label_nodes)

    def load_edges(self, edges: list[dict]) -> None:
        sorted_edges = sorted(edges, key=lambda edge: edge["type"])
        for rel_type, group in groupby(sorted_edges, key=lambda edge: edge["type"]):
            self._load_rel_batch(rel_type, list(group))

    def _load_label_nodes(self, label: str, nodes: list[dict]) -> None:
        if not nodes:
            return
        key = _LABEL_KEY_MAP.get(label, "id")
        query = f"""
            UNWIND $batch AS n
            MERGE (node:{label} {{{key}: n.{key}}})
            SET node += n
        """
        count = self._run_batched(query, nodes)
        logger.debug("노드 적재: :%s %d건", label, count)

    def _load_rel_batch(self, rel_type: str, edges: list[dict]) -> None:
        groups: dict[tuple[str, str], list[dict]] = {}
        for edge in edges:
            key = (edge.get("from_label", ""), edge.get("to_label", ""))
            groups.setdefault(key, []).append(edge)

        for (from_label, to_label), group in groups.items():
            from_key = _LABEL_KEY_MAP.get(from_label, "id")
            to_key = _LABEL_KEY_MAP.get(to_label, "id")
            enriched = [{**edge, "props": self._edge_props(edge)} for edge in group]
            query = f"""
                UNWIND $batch AS e
                MATCH (a:{from_label} {{{from_key}: e.from_id}})
                MATCH (b:{to_label} {{{to_key}: e.to_id}})
                MERGE (a)-[r:{rel_type}]->(b)
                SET r += e.props
            """
            count = self._run_batched(query, enriched)
            logger.debug("관계 적재: :%s [%s->%s] %d건", rel_type, from_label, to_label, count)

    def _run_batched(self, query: str, items: list[dict]) -> int:
        total = 0
        for index in range(0, len(items), self._batch_size):
            batch = items[index: index + self._batch_size]
            self._session.run(query, batch=batch).consume()
            total += len(batch)
        return total

    @staticmethod
    def _dedupe_nodes(nodes: list[dict]) -> list[dict]:
        deduped: dict[tuple[str, str], dict] = {}
        for node in nodes:
            label = node["label"]
            key_name = _LABEL_KEY_MAP.get(label, "id")
            key_value = node.get(key_name)
            if key_value is None:
                continue
            deduped[(label, str(key_value))] = node
        return list(deduped.values())

    @staticmethod
    def _edge_props(edge: dict) -> dict:
        excluded = {"type", "from_id", "to_id", "from_label", "to_label", "props"}
        return {key: value for key, value in edge.items() if key not in excluded}
