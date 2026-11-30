resource "aws_glue_catalog_database" "logs" {
  name        = "infra_pilates_logs"
  description = "Catalogo dos logs NDJSON armazenados no bucket bronze"
}

resource "aws_glue_crawler" "logs" {
  name          = "infra-pilates-logs"
  database_name = aws_glue_catalog_database.logs.name
  role          = "arn:aws:iam::${data.aws_caller_identity.current.account_id}:role/LabRole"
  table_prefix  = "pilates_"

  s3_target {
    path = "s3://${local.bronze_bucket}/logs/"
  }

  schema_change_policy {
    update_behavior = "UPDATE_IN_DATABASE"
    delete_behavior = "LOG"
  }

  recrawl_policy {
    recrawl_behavior = "CRAWL_EVERYTHING"
  }
}

resource "aws_athena_workgroup" "logs" {
  name        = "infra-pilates-logs"
  description = "Consultas Athena para logs do bucket bronze"

  configuration {
    enforce_workgroup_configuration    = true
    publish_cloudwatch_metrics_enabled = true

    result_configuration {
      output_location = "s3://${local.bronze_bucket}/athena-results/"

      encryption_configuration {
        encryption_option = "SSE_S3"
      }
    }
  }
}

resource "aws_glue_catalog_database" "vigitel" {
  name        = "infra_pilates_vigitel"
  description = "Catalogo dos dados CSV do Vigitel armazenados no bucket bronze"
}

resource "aws_glue_crawler" "vigitel" {
  name          = "infra-pilates-vigitel"
  database_name = aws_glue_catalog_database.vigitel.name
  role          = "arn:aws:iam::${data.aws_caller_identity.current.account_id}:role/LabRole"
  table_prefix  = "vigitel_"

  s3_target {
    path = "s3://${local.bronze_bucket}/vigitel/csv/"
  }

  schema_change_policy {
    update_behavior = "UPDATE_IN_DATABASE"
    delete_behavior = "LOG"
  }

  recrawl_policy {
    recrawl_behavior = "CRAWL_EVERYTHING"
  }
}

resource "aws_athena_workgroup" "vigitel" {
  name        = "infra-pilates-vigitel"
  description = "Consultas Athena para os dados do Vigitel"

  configuration {
    enforce_workgroup_configuration    = true
    publish_cloudwatch_metrics_enabled = true

    result_configuration {
      output_location = "s3://${local.bronze_bucket}/athena-results/vigitel/"

      encryption_configuration {
        encryption_option = "SSE_S3"
      }
    }
  }
}

resource "aws_glue_catalog_database" "silver" {
  name        = "infra_pilates_silver"
  description = "Catalogo dos dados recortados na camada silver"
}

resource "aws_glue_crawler" "silver_vigitel" {
  name          = "infra-pilates-silver-vigitel"
  database_name = aws_glue_catalog_database.silver.name
  role          = "arn:aws:iam::${data.aws_caller_identity.current.account_id}:role/LabRole"
  table_prefix  = "silver_vigitel_"

  s3_target {
    path = "s3://${local.silver_bucket}/vigitel/"
  }

  schema_change_policy {
    update_behavior = "UPDATE_IN_DATABASE"
    delete_behavior = "LOG"
  }

  recrawl_policy {
    recrawl_behavior = "CRAWL_EVERYTHING"
  }
}

resource "aws_glue_crawler" "silver_sidra" {
  name          = "infra-pilates-silver-sidra"
  database_name = aws_glue_catalog_database.silver.name
  role          = "arn:aws:iam::${data.aws_caller_identity.current.account_id}:role/LabRole"
  table_prefix  = "silver_sidra_"

  s3_target {
    path = "s3://${local.silver_bucket}/sidra/"
  }

  schema_change_policy {
    update_behavior = "UPDATE_IN_DATABASE"
    delete_behavior = "LOG"
  }

  recrawl_policy {
    recrawl_behavior = "CRAWL_EVERYTHING"
  }
}

resource "aws_glue_crawler" "silver_google_trends" {
  name          = "infra-pilates-silver-google-trends"
  database_name = aws_glue_catalog_database.silver.name
  role          = "arn:aws:iam::${data.aws_caller_identity.current.account_id}:role/LabRole"
  table_prefix  = "silver_google_trends_"

  s3_target {
    path = "s3://${local.silver_bucket}/google_trends/"
  }

  schema_change_policy {
    update_behavior = "UPDATE_IN_DATABASE"
    delete_behavior = "LOG"
  }

  recrawl_policy {
    recrawl_behavior = "CRAWL_EVERYTHING"
  }
}

resource "aws_glue_catalog_database" "gold" {
  name        = "infra_pilates_gold"
  description = "Catalogo das agregacoes usadas pelo dashboard Grafana"
}

resource "aws_glue_catalog_table" "gold_vigitel_atividade_fisica_por_ano" {
  name          = "vigitel_atividade_fisica_por_ano"
  database_name = aws_glue_catalog_database.gold.name
  table_type    = "EXTERNAL_TABLE"

  parameters = {
    classification           = "csv"
    "skip.header.line.count" = "1"
  }

  storage_descriptor {
    location      = "s3://${local.gold_bucket}/analytics/csv/vigitel-atividade-fisica-por-ano/"
    input_format  = "org.apache.hadoop.mapred.TextInputFormat"
    output_format = "org.apache.hadoop.hive.ql.io.HiveIgnoreKeyTextOutputFormat"
    compressed    = false

    ser_de_info {
      name                  = "OpenCSVSerde"
      serialization_library = "org.apache.hadoop.hive.serde2.OpenCSVSerde"

      parameters = {
        separatorChar = ","
        quoteChar     = "\""
        escapeChar    = "\\"
      }
    }

    columns {
      name = "periodo"
      type = "string"
    }
    columns {
      name = "ano"
      type = "string"
    }
    columns {
      name = "prevalencia_atividade_fisica_pct"
      type = "string"
    }
    columns {
      name = "amostra_valida"
      type = "string"
    }
    columns {
      name = "origem_indicador"
      type = "string"
    }
    columns {
      name = "fonte"
      type = "string"
    }
  }
}

resource "aws_glue_catalog_table" "gold_sidra_home_office_por_ano" {
  name          = "sidra_home_office_por_ano"
  database_name = aws_glue_catalog_database.gold.name
  table_type    = "EXTERNAL_TABLE"

  parameters = {
    classification           = "csv"
    "skip.header.line.count" = "1"
  }

  storage_descriptor {
    location      = "s3://${local.gold_bucket}/analytics/csv/sidra-home-office-por-ano/"
    input_format  = "org.apache.hadoop.mapred.TextInputFormat"
    output_format = "org.apache.hadoop.hive.ql.io.HiveIgnoreKeyTextOutputFormat"
    compressed    = false

    ser_de_info {
      name                  = "OpenCSVSerde"
      serialization_library = "org.apache.hadoop.hive.serde2.OpenCSVSerde"

      parameters = {
        separatorChar = ","
        quoteChar     = "\""
        escapeChar    = "\\"
      }
    }

    columns {
      name = "periodo"
      type = "string"
    }
    columns {
      name = "ano"
      type = "string"
    }
    columns {
      name = "percentual_home_office"
      type = "string"
    }
    columns {
      name = "amostra"
      type = "string"
    }
    columns {
      name = "fonte"
      type = "string"
    }
  }
}

resource "aws_glue_catalog_table" "gold_google_trends_interesse_por_ano" {
  name          = "google_trends_interesse_por_ano"
  database_name = aws_glue_catalog_database.gold.name
  table_type    = "EXTERNAL_TABLE"

  parameters = {
    classification           = "csv"
    "skip.header.line.count" = "1"
  }

  storage_descriptor {
    location      = "s3://${local.gold_bucket}/analytics/csv/google-trends-interesse-por-ano/"
    input_format  = "org.apache.hadoop.mapred.TextInputFormat"
    output_format = "org.apache.hadoop.hive.ql.io.HiveIgnoreKeyTextOutputFormat"
    compressed    = false

    ser_de_info {
      name                  = "OpenCSVSerde"
      serialization_library = "org.apache.hadoop.hive.serde2.OpenCSVSerde"

      parameters = {
        separatorChar = ","
        quoteChar     = "\""
        escapeChar    = "\\"
      }
    }

    columns {
      name = "periodo"
      type = "string"
    }
    columns {
      name = "ano"
      type = "string"
    }
    columns {
      name = "termo"
      type = "string"
    }
    columns {
      name = "indice_medio"
      type = "string"
    }
    columns {
      name = "indice_maximo"
      type = "string"
    }
    columns {
      name = "observacoes"
      type = "string"
    }
    columns {
      name = "fonte"
      type = "string"
    }
  }
}

resource "aws_glue_catalog_table" "gold_google_trends_interesse_mensal" {
  name          = "google_trends_interesse_mensal"
  database_name = aws_glue_catalog_database.gold.name
  table_type    = "EXTERNAL_TABLE"

  parameters = {
    classification           = "csv"
    "skip.header.line.count" = "1"
  }

  storage_descriptor {
    location      = "s3://${local.gold_bucket}/analytics/csv/google-trends-interesse-mensal/"
    input_format  = "org.apache.hadoop.mapred.TextInputFormat"
    output_format = "org.apache.hadoop.hive.ql.io.HiveIgnoreKeyTextOutputFormat"
    compressed    = false

    ser_de_info {
      name                  = "OpenCSVSerde"
      serialization_library = "org.apache.hadoop.hive.serde2.OpenCSVSerde"

      parameters = {
        separatorChar = ","
        quoteChar     = "\""
        escapeChar    = "\\"
      }
    }

    columns {
      name = "data"
      type = "string"
    }
    columns {
      name = "ano"
      type = "string"
    }
    columns {
      name = "termo"
      type = "string"
    }
    columns {
      name = "indice_busca"
      type = "string"
    }
    columns {
      name = "resolucao"
      type = "string"
    }
    columns {
      name = "geo"
      type = "string"
    }
    columns {
      name = "parcial"
      type = "string"
    }
  }
}

resource "aws_glue_catalog_table" "gold_google_trends_interesse_semanal" {
  name          = "google_trends_interesse_semanal"
  database_name = aws_glue_catalog_database.gold.name
  table_type    = "EXTERNAL_TABLE"

  parameters = {
    classification           = "csv"
    "skip.header.line.count" = "1"
  }

  storage_descriptor {
    location      = "s3://${local.gold_bucket}/analytics/csv/google-trends-interesse-semanal/"
    input_format  = "org.apache.hadoop.mapred.TextInputFormat"
    output_format = "org.apache.hadoop.hive.ql.io.HiveIgnoreKeyTextOutputFormat"
    compressed    = false

    ser_de_info {
      name                  = "OpenCSVSerde"
      serialization_library = "org.apache.hadoop.hive.serde2.OpenCSVSerde"

      parameters = {
        separatorChar = ","
        quoteChar     = "\""
        escapeChar    = "\\"
      }
    }

    columns {
      name = "data"
      type = "string"
    }
    columns {
      name = "ano"
      type = "string"
    }
    columns {
      name = "termo"
      type = "string"
    }
    columns {
      name = "indice_busca"
      type = "string"
    }
    columns {
      name = "resolucao"
      type = "string"
    }
    columns {
      name = "geo"
      type = "string"
    }
    columns {
      name = "parcial"
      type = "string"
    }
  }
}

resource "aws_glue_catalog_table" "gold_pilates_insights" {
  name          = "pilates_insights"
  database_name = aws_glue_catalog_database.gold.name
  table_type    = "EXTERNAL_TABLE"

  parameters = {
    classification           = "csv"
    "skip.header.line.count" = "1"
  }

  storage_descriptor {
    location      = "s3://${local.gold_bucket}/analytics/csv/pilates-insights/"
    input_format  = "org.apache.hadoop.mapred.TextInputFormat"
    output_format = "org.apache.hadoop.hive.ql.io.HiveIgnoreKeyTextOutputFormat"
    compressed    = false

    ser_de_info {
      name                  = "OpenCSVSerde"
      serialization_library = "org.apache.hadoop.hive.serde2.OpenCSVSerde"

      parameters = {
        separatorChar = ","
        quoteChar     = "\""
        escapeChar    = "\\"
      }
    }

    columns {
      name = "periodo"
      type = "string"
    }
    columns {
      name = "ano"
      type = "string"
    }
    columns {
      name = "percentual_atividade_fisica"
      type = "string"
    }
    columns {
      name = "percentual_home_office"
      type = "string"
    }
    columns {
      name = "indice_interesse_pilates"
      type = "string"
    }
    columns {
      name = "indice_interesse_home_office"
      type = "string"
    }
    columns {
      name = "indice_interesse_atividade_fisica"
      type = "string"
    }
  }
}

resource "aws_glue_catalog_table" "gold_dashboard_metricas" {
  name          = "dashboard_metricas"
  database_name = aws_glue_catalog_database.gold.name
  table_type    = "EXTERNAL_TABLE"

  parameters = {
    classification           = "csv"
    "skip.header.line.count" = "1"
  }

  storage_descriptor {
    location      = "s3://${local.gold_bucket}/analytics/csv/dashboard-metricas/"
    input_format  = "org.apache.hadoop.mapred.TextInputFormat"
    output_format = "org.apache.hadoop.hive.ql.io.HiveIgnoreKeyTextOutputFormat"
    compressed    = false

    ser_de_info {
      name                  = "OpenCSVSerde"
      serialization_library = "org.apache.hadoop.hive.serde2.OpenCSVSerde"

      parameters = {
        separatorChar = ","
        quoteChar     = "\""
        escapeChar    = "\\"
      }
    }

    columns {
      name = "correlacao_atividade_fisica_pilates"
      type = "string"
    }
    columns {
      name = "correlacao_home_office_pilates"
      type = "string"
    }
    columns {
      name = "correlacao_atividade_fisica_home_office"
      type = "string"
    }
    columns {
      name = "ultimo_ano"
      type = "string"
    }
    columns {
      name = "ultima_prevalencia_atividade_fisica_pct"
      type = "string"
    }
    columns {
      name = "ultimo_percentual_home_office"
      type = "string"
    }
    columns {
      name = "ultimo_indice_interesse_pilates"
      type = "string"
    }
    columns {
      name = "primeiro_ano_pilates"
      type = "string"
    }
    columns {
      name = "variacao_indice_pilates_pct"
      type = "string"
    }
    columns {
      name = "fonte"
      type = "string"
    }
  }
}

resource "aws_glue_catalog_table" "gold_google_trends_termos_relacionados" {
  name          = "google_trends_termos_relacionados"
  database_name = aws_glue_catalog_database.gold.name
  table_type    = "EXTERNAL_TABLE"

  parameters = {
    classification           = "csv"
    "skip.header.line.count" = "1"
  }

  storage_descriptor {
    location      = "s3://${local.gold_bucket}/analytics/csv/google-trends-termos-relacionados/"
    input_format  = "org.apache.hadoop.mapred.TextInputFormat"
    output_format = "org.apache.hadoop.hive.ql.io.HiveIgnoreKeyTextOutputFormat"
    compressed    = false

    ser_de_info {
      name                  = "OpenCSVSerde"
      serialization_library = "org.apache.hadoop.hive.serde2.OpenCSVSerde"

      parameters = {
        separatorChar = ","
        quoteChar     = "\""
        escapeChar    = "\\"
      }
    }

    columns {
      name = "termo"
      type = "string"
    }
    columns {
      name = "tipo"
      type = "string"
    }
    columns {
      name = "consulta_relacionada"
      type = "string"
    }
    columns {
      name = "valor"
      type = "string"
    }
    columns {
      name = "valor_formatado"
      type = "string"
    }
    columns {
      name = "geo"
      type = "string"
    }
  }
}

resource "aws_athena_workgroup" "analytics" {
  name        = "infra-pilates-analytics"
  description = "Consultas Athena para a camada gold e o dashboard Grafana"

  configuration {
    enforce_workgroup_configuration    = true
    publish_cloudwatch_metrics_enabled = true

    result_configuration {
      output_location = "s3://${local.gold_bucket}/athena-results/"

      encryption_configuration {
        encryption_option = "SSE_S3"
      }
    }
  }
}
