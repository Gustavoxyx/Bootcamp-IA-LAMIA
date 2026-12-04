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
    return os.path.exists(ENTRADA)


def limpar_registros(ds, **_):
    vistos = set()
    validos = []
    descartados = {"duplicado": 0, "sem_tamanho": 0, "tamanho_invalido": 0}

    with open(ENTRADA, encoding="utf-8") as f:
        for linha in csv.DictReader(f, delimiter=";"):
            chave = (linha["especie"], linha["local"], linha["data"])
            if chave in vistos:
                descartados["duplicado"] += 1
                continue
            vistos.add(chave)

            if linha["comprimento_cm"].strip() == "":
                descartados["sem_tamanho"] += 1
                continue

            tamanho = float(linha["comprimento_cm"])
            if not MIN_CM <= tamanho <= MAX_CM:
                descartados["tamanho_invalido"] += 1
                continue

            validos.append({**linha, "comprimento_cm": tamanho})

    # sobrescrevo sempre o mesmo arquivo da data, rodar de novo da o mesmo resultado
    with open(f"{SAIDA}/limpos_{ds}.json", "w", encoding="utf-8") as f:
        json.dump(validos, f, ensure_ascii=False, indent=2)

    return {"validos": len(validos), "descartados": descartados}


def gerar_resumo(ds, ti, **_):
    resultado = ti.xcom_pull(task_ids="limpar_registros")
    with open(f"{SAIDA}/limpos_{ds}.json", encoding="utf-8") as f:
        dados = json.load(f)

    por_especie = {}
    for r in dados:
        por_especie.setdefault(r["especie"], []).append(r["comprimento_cm"])

    linhas = [f"resumo do dia {ds}", f"registros validos: {resultado['validos']}"]
    for motivo, qtd in resultado["descartados"].items():
        linhas.append(f"descartados por {motivo}: {qtd}")
    for especie, tamanhos in sorted(por_especie.items()):
        media = sum(tamanhos) / len(tamanhos)
        linhas.append(f"{especie}: {len(tamanhos)} registros, media {media:.2f} cm")

    texto = "\n".join(linhas)
    with open(f"{SAIDA}/resumo_{ds}.txt", "w", encoding="utf-8") as f:
        f.write(texto + "\n")
    print(texto)


with DAG(
    dag_id="pipeline_escorpioes_pratica",
    start_date=datetime(2026, 11, 1),
    schedule="@daily",
    catchup=False,
    default_args={"owner": "gustavo", "retries": 1, "retry_delay": timedelta(minutes=1)},
    tags=["pratica", "escorpioes"],
) as dag:

    esperar_arquivo = PythonSensor(
        task_id="esperar_arquivo",
        python_callable=arquivo_existe,
        poke_interval=5,
        timeout=30,
    )

    criar_pasta = BashOperator(
        task_id="criar_pasta",
        bash_command=f"mkdir -p {SAIDA}",
    )

    limpar = PythonOperator(
        task_id="limpar_registros",
        python_callable=limpar_registros,
    )

    resumo = PythonOperator(
        task_id="gerar_resumo",
        python_callable=gerar_resumo,
    )

    avisar = BashOperator(
        task_id="avisar_fim",
        bash_command=f'echo "pipeline dos escorpioes terminou em $(date)" >> {SAIDA}/log_pratica.txt',
    )

    esperar_arquivo >> criar_pasta >> limpar >> resumo >> avisar
