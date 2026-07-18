import os
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml


_ENV_PATTERN = re.compile(r"\$\{([A-Za-z_][A-Za-z0-9_]*)(?::-(.*?))?\}")


@dataclass
class ProjectOptions:
    id: str
    name: str


@dataclass
class SourceOptions:
    mode: str
    base_path: str
    include_tests: bool
    file_encoding: str


@dataclass
class Neo4jOptions:
    uri: str
    user: str
    password: str
    database: str


@dataclass
class IngestionOptions:
    batch_size: int
    log_level: str


@dataclass
class PipelineConfig:
    project: ProjectOptions
    source: SourceOptions
    neo4j: Neo4jOptions
    ingestion: IngestionOptions


def load_pipeline_config(config_path: str | Path) -> PipelineConfig:
    path = Path(config_path).resolve()
    if not path.exists():
        raise FileNotFoundError(f"설정 파일이 존재하지 않습니다: {path}")

    raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    data = _expand_env(raw)

    project = data.get("project", {})
    source = data.get("source", {})
    neo4j = data.get("neo4j", {})
    ingestion = data.get("ingestion", {})

    return PipelineConfig(
        project=ProjectOptions(
            id=str(project.get("id", "backend-model")),
            name=str(project.get("name", "backend-model")),
        ),
        source=SourceOptions(
            mode=str(source.get("mode", "local")),
            base_path=str(source.get("base_path", "")),
            include_tests=bool(source.get("include_tests", False)),
            file_encoding=str(source.get("file_encoding", "utf-8")),
        ),
        neo4j=Neo4jOptions(
            uri=str(neo4j.get("uri", "bolt://localhost:7687")),
            user=str(neo4j.get("user", "neo4j")),
            password=str(neo4j.get("password", "")),
            database=str(neo4j.get("database", "neo4j")),
        ),
        ingestion=IngestionOptions(
            batch_size=int(ingestion.get("batch_size", 500)),
            log_level=str(ingestion.get("log_level", "INFO")),
        ),
    )


def _expand_env(value: Any) -> Any:
    if isinstance(value, dict):
        return {key: _expand_env(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_expand_env(item) for item in value]
    if isinstance(value, str):
        return _ENV_PATTERN.sub(_env_replacement, value)
    return value


def _env_replacement(match: re.Match[str]) -> str:
    name = match.group(1)
    default = match.group(2) or ""
    return os.getenv(name, default)
