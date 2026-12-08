# dag da prática, no tema do meu app que identifica escorpião
# a ideia é limpar os registros brutos todo dia antes de qualquer coisa usar esse dado
import csv
import json
import os
from datetime import datetime, timedelta

from airflow import DAG
from airflow.operators.bash import BashOperator
from airflow.operators.python import PythonOperator
from airflow.sensors.python import PythonSensor

# pasta onde ficam os arquivos, no astro é essa, mas dá pra trocar pela variável de ambiente
PASTA = os.environ.get("ESCORPIOES_DIR", "/usr/local/airflow/dags/files")
ENTRADA = f"{PASTA}/registros_escorpioes_pratica.txt"
SAIDA = f"{PASTA}/saida_escorpioes"

# tamanho que eu aceito como valido pra um escorpiao
MIN_CM = 1.0
MAX_CM = 20.0


def arquivo_existe():
    # é isso que o sensor fica perguntando de tempos em tempos
    # se eu não checar antes, a task de limpeza quebra quando o arquivo atrasa
    return os.path.exists(ENTRADA)


def limpar_registros(ds, **_):
    # o ds é a data da execução que o airflow passa sozinho
    # uso ele no nome do arquivo pra cada dia ter a saída dele
    vistos = set()
    validos = []
    descartados = {"duplicado": 0, "sem_tamanho": 0, "tamanho_invalido": 0}

    with open(ENTRADA, encoding="utf-8") as f:
        for linha in csv.DictReader(f, delimiter=";"):
            # espécie, local e data juntos me dizem se é o mesmo bicho lançado duas vezes
            chave = (linha["especie"], linha["local"], linha["data"])
            if chave in vistos:
                descartados["duplicado"] += 1
                continue
            vistos.add(chave)

            # registro sem tamanho não entra na média, então descarto antes
            if linha["comprimento_cm"].strip() == "":
                descartados["sem_tamanho"] += 1
                continue

            # aqui pego o negativo e qualquer valor absurdo que não existe em escorpião
            tamanho = float(linha["comprimento_cm"])
            if not MIN_CM <= tamanho <= MAX_CM:
                descartados["tamanho_invalido"] += 1
                continue

            # guardo o registro já com o tamanho virado número, não mais texto
            validos.append({**linha, "comprimento_cm": tamanho})

    # sobrescrevo sempre o mesmo arquivo da data, rodar de novo da o mesmo resultado
    with open(f"{SAIDA}/limpos_{ds}.json", "w", encoding="utf-8") as f:
        json.dump(validos, f, ensure_ascii=False, indent=2)

    # só a contagem vai pro xcom, os registros mesmo vão pelo arquivo
    return {"validos": len(validos), "descartados": descartados}


def gerar_resumo(ds, ti, **_):
    # pego do xcom só os números que a task anterior devolveu
    resultado = ti.xcom_pull(task_ids="limpar_registros")
    # e leio os registros do json, porque dado grande não passa por xcom
    with open(f"{SAIDA}/limpos_{ds}.json", encoding="utf-8") as f:
        dados = json.load(f)

    # junto os tamanhos de cada espécie numa lista pra calcular a média depois
    por_especie = {}
    for r in dados:
        por_especie.setdefault(r["especie"], []).append(r["comprimento_cm"])

    # monto o relatório linha por linha, primeiro o que entrou e o que caiu fora
    linhas = [f"resumo do dia {ds}", f"registros validos: {resultado['validos']}"]
    for motivo, qtd in resultado["descartados"].items():
        linhas.append(f"descartados por {motivo}: {qtd}")
    # e depois a média de tamanho por espécie, ordenada pra sair sempre igual
    for especie, tamanhos in sorted(por_especie.items()):
        media = sum(tamanhos) / len(tamanhos)
        linhas.append(f"{especie}: {len(tamanhos)} registros, media {media:.2f} cm")

    # esse arquivo também leva a data no nome e é sobrescrito
    texto = "\n".join(linhas)
    with open(f"{SAIDA}/resumo_{ds}.txt", "w", encoding="utf-8") as f:
        f.write(texto + "\n")
    print(texto)


with DAG(
    dag_id="pipeline_escorpioes_pratica",
    # a data de início é só a referência de onde o airflow começa a contar
    start_date=datetime(2026, 11, 1),
    schedule="@daily",
    # deixo falso pra ele não criar de uma vez todas as execuções perdidas desde novembro
    catchup=False,
    # o que vale pra todas as tasks, se uma falhar ele tenta mais uma vez depois de um minuto
    default_args={"owner": "gustavo", "retries": 1, "retry_delay": timedelta(minutes=1)},
    tags=["pratica", "escorpioes"],
) as dag:

    # fica perguntando de 5 em 5 segundos se o arquivo chegou, desiste em 30
    esperar_arquivo = PythonSensor(
        task_id="esperar_arquivo",
        python_callable=arquivo_existe,
        poke_interval=5,
        timeout=30,
    )

    # o -p não reclama se a pasta já existir, então posso rodar quantas vezes quiser
    criar_pasta = BashOperator(
        task_id="criar_pasta",
        bash_command=f"mkdir -p {SAIDA}",
    )

    # tira duplicata, vazio e tamanho inválido e grava o json do dia
    limpar = PythonOperator(
        task_id="limpar_registros",
        python_callable=limpar_registros,
    )

    # lê o json que a anterior gravou e calcula a média por espécie
    resumo = PythonOperator(
        task_id="gerar_resumo",
        python_callable=gerar_resumo,
    )

    # esse é o único que acrescenta linha em vez de sobrescrever, de propósito
    avisar = BashOperator(
        task_id="avisar_fim",
        bash_command=f'echo "pipeline dos escorpioes terminou em $(date)" >> {SAIDA}/log_pratica.txt',
    )

    # a ordem das tasks, se uma falhar o airflow nem tenta a de baixo
    esperar_arquivo >> criar_pasta >> limpar >> resumo >> avisar
