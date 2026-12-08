# testes da minha dag, rodo com pytest de dentro da pasta pratica
# a ideia é pegar erro antes de subir a dag, sem precisar abrir a interface do airflow
import os

from airflow.models import DagBag

# uso a pasta deste arquivo pra achar a dag, assim o teste roda de qualquer lugar
PASTA = os.path.dirname(os.path.abspath(__file__))


def test_dag_carrega_sem_erro():
    # o DagBag varre a pasta e tenta importar tudo que parece dag
    dagbag = DagBag(dag_folder=PASTA, include_examples=False)
    # se eu errar um import ou o nome de um operator, o erro aparece aqui
    assert dagbag.import_errors == {}
    # e confiro que a minha dag realmente foi carregada, não só que não deu erro
    assert "pipeline_escorpioes_pratica" in dagbag.dags


def test_ordem_das_tasks():
    dagbag = DagBag(dag_folder=PASTA, include_examples=False)
    dag = dagbag.get_dag("pipeline_escorpioes_pratica")
    # a ordem importa, se o resumo rodar antes da limpeza ele lê um json que não existe
    assert [t.task_id for t in dag.topological_sort()] == [
        "esperar_arquivo", "criar_pasta", "limpar_registros", "gerar_resumo", "avisar_fim"
    ]
    # catchup ligado criaria uma execução pra cada dia desde novembro, então garanto que está off
    assert dag.catchup is False
