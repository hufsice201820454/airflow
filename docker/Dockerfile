ARG AIRFLOW_IMAGE_NAME=apache/airflow:2.10.5-python3.11
FROM ${AIRFLOW_IMAGE_NAME}

COPY requirements.txt /requirements.txt
RUN pip install --no-cache-dir -r /requirements.txt

COPY DAG /opt/airflow/dags
COPY tasks /opt/airflow/tasks
COPY utils /opt/airflow/utils
COPY config /opt/airflow/config

ENV PYTHONPATH="/opt/airflow:${PYTHONPATH}"
