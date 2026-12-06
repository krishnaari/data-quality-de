"""Airflow DAG (Amazon MWAA or any Airflow 2.7+): each pipeline load is followed by a reconciliation gate.

  load_<pipeline>  ->  dq_gate_<pipeline>  ->  publish

The gate runs `dqde validate --fail-on-incomplete` for that pipeline and business date. If the
target is not COMPLETE, the task fails, publish never runs, and the reconciliation report and
diagnosis (root cause, action, owner) are already in the cloud database for the on-call engineer.
The validation model is rebuilt only when the mapping document changes (weekly check below).
"""
from __future__ import annotations

from datetime import datetime, timedelta

from airflow import DAG
from airflow.operators.bash import BashOperator

DEFAULTS = {"owner": "data-engineering", "retries": 1, "retry_delay": timedelta(minutes=10)}
DS = "{{ ds }}"
PIPELINES = ["customer_dim_load", "invoice_fact_load", "payment_fact_load"]

with DAG("billing_loads_with_dq_gate", start_date=datetime(2026, 11, 1), schedule="0 3 * * *", catchup=False,
         max_active_runs=1, default_args=DEFAULTS, tags=["data-quality", "reconciliation"]) as dag:
    publish = BashOperator(task_id="publish", bash_command="echo 'promote validated partitions to consumers'")
    for name in PIPELINES:
        load = BashOperator(task_id=f"load_{name}", bash_command=f"run-pipeline {name} --business-date {DS}")
        gate = BashOperator(task_id=f"dq_gate_{name}",
                            bash_command=f"dqde validate --pipeline {name} --start {DS} --end {DS} --fail-on-incomplete")
        load >> gate >> publish

with DAG("dq_validation_model_refresh", start_date=datetime(2026, 11, 1), schedule="@weekly", catchup=False,
         default_args=DEFAULTS, tags=["data-quality"]) as refresh:
    BashOperator(task_id="read_mapping", bash_command="dqde read mappings/") >> \
        BashOperator(task_id="build_model", bash_command="dqde build mappings/")
