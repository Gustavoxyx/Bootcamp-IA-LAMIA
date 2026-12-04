from airflow.models import DagBag


def test_dag_carrega_sem_erro():
    dagbag = DagBag(dag_folder=".", include_examples=False)
    assert dagbag.import_errors == {}
    assert "pipeline_escorpioes_pratica" in dagbag.dags


def test_ordem_das_tasks():
    dagbag = DagBag(dag_folder=".", include_examples=False)
    dag = dagbag.get_dag("pipeline_escorpioes_pratica")
    assert [t.task_id for t in dag.topological_sort()] == [
        "esperar_arquivo", "criar_pasta", "limpar_registros", "gerar_resumo", "avisar_fim"
    ]
    assert dag.catchup is False
