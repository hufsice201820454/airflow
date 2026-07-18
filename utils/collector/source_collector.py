import logging
from dataclasses import dataclass
from pathlib import Path

logger = logging.getLogger(__name__)


@dataclass
class CollectorOptions:
    mode: str = "local"
    base_path: str = ""
    include_tests: bool = False
    file_encoding: str = "utf-8"


class SourceCollector:
    _IGNORED_DIRS = {
        ".git",
        ".mypy_cache",
        ".pytest_cache",
        ".ruff_cache",
        ".venv",
        "__pycache__",
        "build",
        "dist",
        "node_modules",
        "site-packages",
        "venv",
    }

    def collect(self, config: CollectorOptions) -> dict[str, str]:
        if config.mode != "local":
            raise NotImplementedError("현재는 local 모드만 지원합니다.")
        return self._collect_local(
            config.base_path,
            include_tests=config.include_tests,
            encoding=config.file_encoding,
        )

    def _collect_local(
        self,
        base_path: str,
        include_tests: bool = False,
        encoding: str = "utf-8",
    ) -> dict[str, str]:
        root = Path(base_path).resolve()
        if not root.exists():
            raise FileNotFoundError(f"지정한 경로가 존재하지 않습니다: {base_path}")

        sources: dict[str, str] = {}
        skipped = 0
        for py_file in root.rglob("*.py"):
            rel_path = str(py_file.relative_to(root)).replace("\\", "/")
            if self._should_skip(py_file, rel_path, include_tests):
                skipped += 1
                continue

            source = self._read_file(py_file, encoding)
            if source is not None:
                sources[rel_path] = source

        logger.info("Python 파일 수집 완료: %d개, 제외: %d개", len(sources), skipped)
        return sources

    def _should_skip(self, path: Path, rel_path: str, include_tests: bool) -> bool:
        parts = {part.lower() for part in path.parts}
        if parts & self._IGNORED_DIRS:
            return True
        if include_tests:
            return False
        lower = rel_path.lower()
        return (
            lower.startswith("tests/")
            or lower.startswith("test/")
            or "/tests/" in lower
            or "/test/" in lower
            or lower.endswith("_test.py")
            or Path(lower).name.startswith("test_")
        )

    @staticmethod
    def _read_file(path: Path, encoding: str) -> str | None:
        try:
            return path.read_text(encoding=encoding, errors="replace")
        except Exception as exc:
            logger.warning("파일 읽기 실패: %s - %s", path, exc)
            return None
