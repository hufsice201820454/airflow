import hashlib
import logging

from neo4j import Session

logger = logging.getLogger(__name__)


class IncrementalTracker:
    def __init__(self, session: Session):
        self._session = session

    def get_changed_files(self, sources: dict[str, str]) -> dict[str, str]:
        stored = self._load_stored_hashes()
        changed: dict[str, str] = {}
        current_paths = set(sources.keys())

        for path, source in sources.items():
            current_hash = self.compute_hash(source)
            if stored.get(path) != current_hash:
                changed[path] = source

        deleted_paths = set(stored.keys()) - current_paths
        if deleted_paths:
            self._delete_removed_files(list(deleted_paths))

        logger.info(
            "변경 감지: 신규/변경 %d개, 삭제 %d개, 스킵 %d개",
            len(changed),
            len(deleted_paths),
            len(sources) - len(changed),
        )
        return changed

    @staticmethod
    def compute_hash(source: str) -> str:
        return hashlib.sha256(source.encode("utf-8", errors="replace")).hexdigest()

    def _load_stored_hashes(self) -> dict[str, str]:
        result = self._session.run(
            "MATCH (f:PythonFile) RETURN f.path AS path, f.contentHash AS hash"
        )
        return {
            record["path"]: record["hash"]
            for record in result
            if record["path"] is not None and record["hash"] is not None
        }

    def _delete_removed_files(self, paths: list[str]) -> None:
        self._session.run(
            """
            UNWIND $paths AS p
            MATCH (f:PythonFile {path: p})
            OPTIONAL MATCH (f)-[:DECLARES]->(n)
            DETACH DELETE f, n
            """,
            paths=paths,
        ).consume()
