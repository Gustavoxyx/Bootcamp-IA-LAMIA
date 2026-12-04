# aqui eu importo o que preciso do airflow pra montar a dag
from airflow import DAG
from datetime import datetime, timedelta
from airflow.providers.http.sensors.http import HttpSensor
from airflow.sensors.filesystem import FileSensor
from airflow.operators.python import PythonOperator
from airflow.operators.bash import BashOperator
from airflow.operators.email import EmailOperator

# o slack eu uso só pra avisar no final
from airflow.providers.slack.operators.slack_webhook import SlackWebhookOperator
import json
import csv
import requests
import logging

# argumentos padrão que valem pra todas as tasks da dag
default_args = {
    "owner": "airflow",
    # se alguma task falhar o airflow tenta mandar email
    "email_on_failure": True,
    "start_date": datetime(2021, 1, 1),
    # tenta de novo 2 vezes antes de desistir
    "retries": 2,
    "retry_delay": timedelta(minutes=5),
}

# essa primeira versão da função baixa as cotações e salva em json
def download_rates() -> None:
    # caminho antigo da pasta de arquivos
    base_path = "/opt/airflow/dags/files"

    # limpo o json antes de começar pra não acumular de uma execução pra outra
    with open(f"{base_path}/forex_rates.json", "w", encoding="utf-8") as f:
        pass

    # leio o csv com as moedas base e busco a cotação de cada uma
    try:
        with open(f"{base_path}/forex_currencies.csv", encoding="utf-8") as f:
            reader = csv.DictReader(f, delimiter=";")
            for row in reader:
                base = row["base"]
                try:
                    # pergunto pra api pela cotação dessa moeda
                    response = requests.get(
                        f"https://api.exchangeratesapi.io/latest?base={base}",
                        timeout=10,
                    )
                    # se a api devolver erro http já cai no except lá embaixo
                    response.raise_for_status()
                    res = response.json()

                    # só salvo se vier rates e date na resposta
                    if "rates" in res and "date" in res:
                        outdata = {
                            "base": base,
                            "rates": res["rates"],
                            "last_update": res["date"],
                        }
                        # salvo uma linha json por moeda no formato que o spark lê depois
                        with open(
                            f"{base_path}/forex_rates.json",
                            "a",
                            encoding="utf-8",
                        ) as outfile:
                            json.dump(outdata, outfile)
                            outfile.write("\n")
                    # se a resposta vier estranha eu só aviso no log
                    else:
                        logging.warning(f"Invalid API response for {base}: {res}")
                # erro de rede eu registro e levanto de novo pra task falhar e o airflow tentar de novo
                except requests.RequestException as api_error:
                    logging.error(f"API request error for {base}: {api_error}")
                    raise
    # se não achar o csv também falha
    except FileNotFoundError as file_error:
        logging.error(f"CSV file not found: {file_error}")
        raise
    except Exception as e:
        logging.error(f"Unexpected error during processing: {e}")
        raise

# aqui começa a dag, ela se repete mais abaixo e a segunda definição é a que o airflow usa
with DAG(
    dag_id="forex_data_pipeline",
    start_date=datetime(2026, 4, 2),
    # roda uma vez por dia
    schedule="@daily",
    default_args=default_args,
    # catchup true faz o airflow rodar todos os dias perdidos desde a start_date
    # com a data de hoje isso vira umas 245 execuções então cuidado
    catchup=True,
) as dag:

    # primeiro sensor, testa se a api responde e traz rates
    is_forex_rates_available = HttpSensor(
        task_id="is_forex_rates_available",
        method="GET",
        http_conn_id="forex_api",
        endpoint="latest",
        response_check=lambda response: "rates" in response.text,
        poke_interval=5,
        timeout=20,
    )

    # segundo sensor, espera o csv com as moedas aparecer na pasta
    is_forex_currencies_file_available = FileSensor(
        task_id="is_forex_currencies_file_available",
        fs_conn_id="forex_path",
        filepath="forex_currencies.csv",
        poke_interval=5,
        timeout=20,
    )

    # baixa as cotações chamando a função python
    downloading_rates = PythonOperator(
        task_id="download_forex_rates",
        python_callable=download_rates,
    )

    # joga o json pro hdfs
    saving_rates = BashOperator(
        task_id="saving_rates",
        bash_command="""
            hdfs dfs -mkdir -p /forex_data && \
            hdfs dfs -put -f /opt/airflow/dags/files/forex_rates.json /forex_data
        """,
    )

    # cria a tabela no hive se ela ainda não existir
    creating_table = BashOperator(
        task_id="creating_forex_rates_table",
        bash_command="""
            hive -e "
                CREATE EXTERNAL TABLE IF NOT EXISTS forex_rates(
                    base STRING, last_update DATE, eur DOUBLE, usd DOUBLE,
                    nzd DOUBLE, gbp DOUBLE, jpy DOUBLE, cad DOUBLE
                )
                ROW FORMAT DELIMITED FIELDS TERMINATED BY ',' STORED AS TEXTFILE
            "
        """,
    )

    # essa parte do carregamento só simula com echo
    load_forex_rates_table = BashOperator(
        task_id="load_forex_rates_table",
        bash_command="""
            echo "Loading data into Hive table (simulated)"
        """,
    )

    # manda email avisando que deu certo
    sending_email_notification = EmailOperator(
        task_id="sending_email",
        to="airflow_course@yopmail.com",
        subject="forex_data_pipeline",
        html_content="<h3>forex_data_pipeline succeeded</h3>",
    )

    # e manda também no slack
    sending_slack_notification = SlackWebhookOperator(
        task_id="sending_slack",
        slack_webhook_conn_id="slack_conn",
        message="DAG forex_data_pipeline: Done",
        channel="#airflow-exploit",
        username="airflow",
    )

    # ordem das tasks, as duas notificações rodam em paralelo no final
    (
        is_forex_rates_available
        >> is_forex_currencies_file_available
        >> downloading_rates
        >> saving_rates
        >> creating_table
        >> load_forex_rates_table
        >> [sending_email_notification, sending_slack_notification]
    )

# segunda versão do arquivo, mesma dag só que com o caminho do astro
default_args = {
    "owner": "airflow",
    "email_on_failure": True,
    "start_date": datetime(2021, 1, 1),
    "retries": 2,
    "retry_delay": timedelta(minutes=5)
}

# aqui o caminho já é o /usr/local/airflow do astro
def download_rates():
    base_path = '/usr/local/airflow/dags/files'
    # zero o json igual antes
    open(f'{base_path}/forex_rates.json', 'w').close()
    try:
        with open(f'{base_path}/forex_currencies.csv') as f:
            reader = csv.DictReader(f, delimiter=';')
            for row in reader:
                base = row['base']

                # chamo a api direto sem timeout
                res = requests.get(f'https://api.exchangeratesapi.io/latest?base={base}').json()
                
                # só salvo quando a resposta tem rates
                if 'rates' in res:
                    outdata = {'base': base, 'rates': res['rates'], 'last_update': res['date']}
                    with open(f'{base_path}/forex_rates.json', 'a') as outfile:
                        json.dump(outdata, outfile)
                        outfile.write('\n')
                else:
                    print(f"Erro na API para {base}: {res}")
    except Exception as e:
        print(f"Erro no processamento: {e}")
        raise

# mesma dag de novo com o mesmo dag_id
with DAG(
    dag_id="forex_data_pipeline", 
    start_date=datetime(2026, 4, 2),
    schedule="@daily",
    default_args=default_args,
    catchup=True
) as dag:
    
    # sensor da api
    is_forex_rates_available = HttpSensor(
        task_id="is_forex_rates_available",
        method="GET",
        http_conn_id="forex_api",
        endpoint="latest",
        response_check=lambda response: "rates" in response.text,
        poke_interval=5,
        timeout=20
    )

    # sensor do csv
    is_forex_currencies_file_available = FileSensor(
        task_id="is_forex_currencies_file_available",
        fs_conn_id="forex_path",
        filepath="forex_currencies.csv",
        poke_interval=5,
        timeout=20 
    )

    # baixa as cotações
    downloading_rates = PythonOperator(
        task_id="download_forex_rates",
        python_callable=download_rates
    )

    # manda pro hdfs
    saving_rates = BashOperator(
        task_id="saving_rates",
        bash_command="""
            hdfs dfs -mkdir -p /forex_data && \
            hdfs dfs -put -f /usr/local/airflow/dags/files/forex_rates.json /forex_data
        """
    )

    # cria a tabela no hive
    creating_table = BashOperator(
        task_id="creating_forex_rates_table",
        bash_command="""
            hive -e "
                CREATE EXTERNAL TABLE IF NOT EXISTS forex_rates(
                    base STRING, last_update DATE, eur DOUBLE, usd DOUBLE, 
                    nzd DOUBLE, gbp DOUBLE, jpy DOUBLE, cad DOUBLE
                )
                ROW FORMAT DELIMITED FIELDS TERMINATED BY ',' STORED AS TEXTFILE
            "
        """
    )
    
    # carga simulada
    load_forex_rates_table = BashOperator(
        task_id="load_forex_rates_table",
        bash_command="""
            echo "Loading data into Hive table (simulated)"
        """,
    )

    # email de sucesso
    sending_email_notification = EmailOperator(
        task_id="sending_email",
        to="airflow_course@yopmail.com",
        subject="forex_data_pipeline",
        html_content="<h3>forex_data_pipeline succeeded</h3>"
    )

    # aviso no slack
    sending_slack_notification = SlackWebhookOperator(
        task_id="sending_slack",
        slack_webhook_conn_id="slack_conn",
        message="DAG forex_data_pipeline: Done", 
        channel="#airflow-exploit",
        username="airflow"
    )

    # encadeamento das tasks
    is_forex_rates_available >> is_forex_currencies_file_available >> downloading_rates >> saving_rates >> creating_table >> load_forex_rates_table >> [sending_email_notification, sending_slack_notification]
