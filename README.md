# Airflow Graph DB Pipeline

Python 백엔드 저장소를 AST로 파싱하고 Neo4j GraphDB에 적재하는 Airflow DAG 프로젝트입니다.

## Structure

```text
airflow_pipeline/
├── DAG/
│   └── GRAPH_DB_DAG.py
├── tasks/
│   └── graph_embedding.py
├── utils/
│   ├── collector/
│   ├── loader/
│   ├── mapper/
│   ├── models/
│   ├── parser/
│   └── config_loader.py
├── config/
│   └── graph_db_config.yaml
├── docker/
│   └── Dockerfile
└── k8s/
    ├── airflow-pod-operator-rbac.yaml
    ├── airflow-values.yaml
    ├── backend-model-pvc.example.yaml
    └── neo4j-secret.example.yaml
```

## DAG Runtime

`DAG/GRAPH_DB_DAG.py`는 `KubernetesPodOperator`를 사용합니다.

Airflow는 GitSync 또는 사내 DAG 배포 파이프라인으로 이 저장소의 DAG를 자동 등록하는 전제입니다. Git에 커밋되면 Airflow가 `GRAPH_DB_DAG`를 인식하고, DAG 실행 시 `graph-embedding` Pod를 생성합니다.

Pod 내부에서는 `tasks/graph_embedding.py` 하나만 실행 엔트리포인트로 사용합니다.

```bash
python -m tasks.graph_embedding --config /opt/airflow/config/graph_db_config.yaml
```

Pod에는 다음 리소스가 연결됩니다.

- `backend-model-pvc`: `/opt/airflow/data/backend-model`에 읽기 전용 마운트
- `neo4j-secret`: `NEO4J_PASSWORD` 환경변수로 주입
- `graph_db_config.yaml`: 이미지 내부 `/opt/airflow/config/graph_db_config.yaml`

## Local DAG Logic Test

Neo4j에 실제 적재하려면 아래 환경변수를 먼저 설정합니다.

```powershell
cd C:\workspace\AI\airflow_pipeline
$env:SOURCE_REPO_PATH = "C:\workspace\AI\backend-model"
$env:NEO4J_URI = "bolt://localhost:7687"
$env:NEO4J_USER = "neo4j"
$env:NEO4J_PASSWORD = "your-password"
```

Airflow 없이 태스크 클래스를 직접 호출할 수도 있습니다.

```powershell
python -c "from tasks.graph_embedding import EmbeddingTask; print(EmbeddingTask('config/graph_db_config.yaml').run())"
```

## Docker Build

```powershell
cd C:\workspace\AI\airflow_pipeline
docker build -f docker/Dockerfile -t graph-db-airflow:latest .
```

## Kubernetes

`k8s/airflow-values.yaml`은 Apache Airflow Helm chart에 넣을 예시 values입니다.

```powershell
kubectl create namespace airflow
kubectl apply -f k8s/neo4j-secret.example.yaml
kubectl apply -f k8s/backend-model-pvc.example.yaml
kubectl apply -f k8s/airflow-pod-operator-rbac.yaml
helm upgrade --install airflow apache-airflow/airflow -f k8s/airflow-values.yaml
```

`DAG/GRAPH_DB_DAG.py`의 `PIPELINE_IMAGE`, `NAMESPACE`, `SOURCE_REPO_PATH`, PVC 이름은 실제 클러스터 환경에 맞게 조정해야 합니다.
