# aqui eu pego o caminho da pasta onde o spark guarda as tabelas
from os.path import abspath

# imports do spark que vou usar
from pyspark.sql import SparkSession
from pyspark.sql.functions import col

# pasta do warehouse do spark
warehouse_location = abspath("spark-warehouse")

# abro a sessão spark com suporte ao hive pra poder gravar na tabela
spark = (
    SparkSession.builder
    .appName("Forex processing")
    .config("spark.sql.warehouse.dir", warehouse_location)
    .enableHiveSupport()
    .getOrCreate()
)

# leio o json que a dag salvou no hdfs
df = spark.read.json("hdfs://namenode:9000/forex_data/forex_rates.json")

# pego só as colunas que importam e tiro as repetidas
forex_rates = (
    df.select(
        col("base"),
        col("last_update"),
        col("rates.eur"),
        col("rates.usd"),
        col("rates.cad"),
        col("rates.gbp"),
        col("rates.jpy"),
        col("rates.nzd"),
    )
    .dropDuplicates(["base", "last_update"])
    # moeda que veio vazia vira zero
    .fillna(0, subset=["eur", "usd", "cad", "gbp", "jpy", "nzd"])
)

# gravo o resultado na tabela forex_rates do hive
forex_rates.write.mode("append").insertInto("forex_rates")
