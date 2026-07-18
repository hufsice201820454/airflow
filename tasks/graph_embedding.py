import argparse
import logging
import time
from pathlib import Path

from neo4j import GraphDatabase

from utils.collector import CollectorOptions, IncrementalTracker, SourceCollector
from utils.config_loader import PipelineConfig, load_pipeline_config
from utils.loader import Neo4jLoader
from utils.mapper import GraphModelMapper
from utils.models import ModuleInfo
from utils.parser import ComplexityAnalyzer, PythonASTParser

logger = logging.getLogger(__name__)


class EmbeddingTask:
    def __init__(self, config_path: str | Path):
        self.config_path = Path(config_path)

    def run(self, **context) -> dict:
        config = load_pipeline_config(self.config_path)
        logging.getLogger().setLevel(config.ingestion.log_level)

        stats = self._run_ingestion(config)
        logger.info("Graph embedding task completed: %s", stats)
        return stats

    def _run_ingestion(self, config: PipelineConfig) -> dict:
        start_ts = time.time()
        stats = {
            "total_files": 0,
            "changed_files": 0,
            "parsed_modules": 0,
            "nodes": 0,
            "edges": 0,
            "elapsed_sec": 0.0,
        }

        source_path = Path(config.source.base_path).resolve()
        if not source_path.exists():
            raise FileNotFoundError(f"소스 경로가 존재하지 않습니다: {source_path}")

        driver = GraphDatabase.driver(
            config.neo4j.uri,
            auth=(config.neo4j.user, config.neo4j.password),
        )

        try:
            with driver.session(database=config.neo4j.database) as session:
                logger.info("STEP 1. Python 소스 수집")
                collector = SourceCollector()
                all_sources = collector.collect(
                    CollectorOptions(
                        mode=config.source.mode,
                        base_path=str(source_path),
                        include_tests=config.source.include_tests,
                        file_encoding=config.source.file_encoding,
                    )
                )
                stats["total_files"] = len(all_sources)

                logger.info("STEP 2. 증분 변경 감지")
                tracker = IncrementalTracker(session)
                changed = tracker.get_changed_files(all_sources)
                stats["changed_files"] = len(changed)

                if not changed:
                    logger.info("변경된 파일이 없어 적재를 건너뜁니다.")
                    stats["elapsed_sec"] = round(time.time() - start_ts, 2)
                    return stats

                logger.info("STEP 3. Python AST 파싱")
                parser = PythonASTParser()
                modules: list[ModuleInfo] = []
                parse_errors = 0
                for index, (path, source) in enumerate(changed.items(), 1):
                    module = parser.parse(path, source, content_hash=tracker.compute_hash(source))
                    if module:
                        modules.append(module)
                    else:
                        parse_errors += 1
                    if index % 100 == 0:
                        logger.info("파싱 진행: %d / %d", index, len(changed))

                stats["parsed_modules"] = len(modules)
                logger.info("파싱 완료: 성공 %d개, 실패 %d개", len(modules), parse_errors)

                logger.info("STEP 4. 복잡도 분석")
                analyzer = ComplexityAnalyzer()
                modules = [analyzer.enrich(module) for module in modules]

                logger.info("STEP 5. 그래프 모델 변환")
                mapper = GraphModelMapper()
                graph = mapper.map_to_graph(
                    modules,
                    project_id=config.project.id,
                    project_name=config.project.name,
                )
                stats["nodes"] = len(graph.nodes)
                stats["edges"] = len(graph.edges)

                logger.info("STEP 6. Neo4j 적재")
                loader = Neo4jLoader(session, batch_size=config.ingestion.batch_size)
                loader.create_constraints_and_indexes()
                loader.load_nodes_and_edges(graph)
        finally:
            driver.close()

        stats["elapsed_sec"] = round(time.time() - start_ts, 2)
        return stats


def main() -> None:
    parser = argparse.ArgumentParser(description="Run graph embedding ingestion task.")
    parser.add_argument(
        "--config",
        default="/opt/airflow/config/graph_db_config.yaml",
        help="Path to graph DB pipeline YAML config.",
    )
    args = parser.parse_args()

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s - %(message)s",
    )
    stats = EmbeddingTask(config_path=args.config).run()
    logging.info("Graph embedding result: %s", stats)


if __name__ == "__main__":
    main()
