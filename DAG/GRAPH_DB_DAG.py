import pendulum
from airflow import DAG
from airflow.providers.cncf.kubernetes.operators.pod import KubernetesPodOperator
from kubernetes.client import models as k8s

PIPELINE_IMAGE = "your-registry/graph-db-airflow:latest"
NAMESPACE = "airflow"
SOURCE_REPO_PATH = "/opt/airflow/data/backend-model"
CONFIG_PATH = "/opt/airflow/config/graph_db_config.yaml"

source_repo_volume = k8s.V1Volume(
    name="source-repo",
    persistent_volume_claim=k8s.V1PersistentVolumeClaimVolumeSource(
        claim_name="backend-model-pvc",
    ),
)
source_repo_mount = k8s.V1VolumeMount(
    name="source-repo",
    mount_path=SOURCE_REPO_PATH,
    read_only=True,
)

neo4j_password_env = k8s.V1EnvVar(
    name="NEO4J_PASSWORD",
    value_from=k8s.V1EnvVarSource(
        secret_key_ref=k8s.V1SecretKeySelector(
            name="neo4j-secret",
            key="password",
        )
    ),
)


with DAG(
    dag_id="GRAPH_DB_DAG",
    description="Parse Python backend source code and load graph data into Neo4j.",
    start_date=pendulum.datetime(2026, 1, 1, tz="Asia/Seoul"),
    schedule=None,
    catchup=False,
    tags=["graph-db", "python-ingestion", "neo4j"],
) as dag:
    graph_embedding = KubernetesPodOperator(
        task_id="graph_embedding",
        name="graph-embedding",
        namespace=NAMESPACE,
        image=PIPELINE_IMAGE,
        cmds=["python", "-m", "tasks.graph_embedding"],
        arguments=["--config", CONFIG_PATH],
        env_vars=[
            k8s.V1EnvVar(name="SOURCE_REPO_PATH", value=SOURCE_REPO_PATH),
            k8s.V1EnvVar(name="GRAPH_PROJECT_ID", value="backend-model"),
            k8s.V1EnvVar(name="GRAPH_PROJECT_NAME", value="backend-model"),
            k8s.V1EnvVar(name="NEO4J_URI", value="bolt://neo4j:7687"),
            k8s.V1EnvVar(name="NEO4J_USER", value="neo4j"),
            k8s.V1EnvVar(name="NEO4J_DATABASE", value="neo4j"),
            neo4j_password_env,
        ],
        volumes=[source_repo_volume],
        volume_mounts=[source_repo_mount],
        get_logs=True,
        is_delete_operator_pod=True,
        in_cluster=True,
    )
