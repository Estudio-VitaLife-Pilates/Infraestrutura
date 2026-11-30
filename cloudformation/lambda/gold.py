import csv
import json
import os
import tempfile

from common import (
    download_object,
    env,
    latest_object,
    normalize_prefix,
    parse_int,
    parse_number,
    read_csv_rows,
    upload_file,
    write_csv,
)


def _find_object(bucket, prefix, suffix=None):
    try:
        return latest_object(bucket, prefix, suffix=suffix)
    except FileNotFoundError:
        return None


def _read_rows(bucket, key, temp_dir, name):
    if not key:
        return []
    path = download_object(bucket, key, os.path.join(temp_dir, name))
    return list(read_csv_rows(path))


def _period(year):
    return f"{year}-01-01" if year else ""


def _vigitel_gold(rows):
    fields = [
        "periodo",
        "ano",
        "prevalencia_atividade_fisica_pct",
        "amostra_valida",
        "origem_indicador",
        "fonte",
    ]
    groups = {}
    for row in rows:
        year = parse_int(row.get("ano"))
        weight = parse_number(row.get("pesorake2025"))
        status = parse_number(row.get("suficiente_lazer"))
        if year is None or weight is None or status not in {0, 1}:
            continue
        group = groups.setdefault(year, {"total": 0.0, "active": 0.0, "count": 0, "origin": set()})
        group["total"] += weight
        group["active"] += weight if status == 1 else 0.0
        group["count"] += 1
        if row.get("origem_indicador"):
            group["origin"].add(row["origem_indicador"])

    output = []
    for year in sorted(groups):
        group = groups[year]
        if group["total"] <= 0:
            continue
        output.append(
            {
                "periodo": _period(year),
                "ano": year,
                "prevalencia_atividade_fisica_pct": 100 * group["active"] / group["total"],
                "amostra_valida": group["count"],
                "origem_indicador": "+".join(sorted(group["origin"])),
                "fonte": "VIGITEL microdados 2006-2024",
            }
        )
    return output, fields


def _sidra_gold(rows):
    fields = ["periodo", "ano", "percentual_home_office", "amostra", "fonte"]
    groups = {}
    for row in rows:
        year = parse_int(row.get("ano"))
        value = parse_number(row.get("percentual"))
        if year is None or value is None:
            continue
        group = groups.setdefault(year, [])
        group.append(value)

    output = []
    for year in sorted(groups):
        values = groups[year]
        output.append(
            {
                "periodo": _period(year),
                "ano": year,
                "percentual_home_office": sum(values) / len(values),
                "amostra": len(values),
                "fonte": "SIDRA/IBGE tabela 7236",
            }
        )
    return output, fields


def _trends_gold(rows):
    fields = ["periodo", "ano", "termo", "indice_medio", "indice_maximo", "observacoes", "fonte"]
    groups = {}
    for row in rows:
        year = parse_int(row.get("ano"))
        term = (row.get("termo") or "").strip()
        value = parse_number(row.get("indice_busca"))
        if year is None or not term or value is None:
            continue
        group = groups.setdefault((year, term), [])
        group.append(value)

    output = []
    for year, term in sorted(groups):
        values = groups[(year, term)]
        output.append(
            {
                "periodo": _period(year),
                "ano": year,
                "termo": term,
                "indice_medio": sum(values) / len(values),
                "indice_maximo": max(values),
                "observacoes": len(values),
                "fonte": "Google Trends Brasil",
            }
        )
    return output, fields


def _insights_gold(vigitel_rows, sidra_rows, trends_rows):
    fields = [
        "periodo",
        "ano",
        "percentual_atividade_fisica",
        "percentual_home_office",
        "indice_interesse_pilates",
        "indice_interesse_home_office",
        "indice_interesse_atividade_fisica",
    ]
    activity = {row["ano"]: row["prevalencia_atividade_fisica_pct"] for row in vigitel_rows}
    home_office = {row["ano"]: row["percentual_home_office"] for row in sidra_rows}
    trends = {}
    for row in trends_rows:
        term = row["termo"].strip().lower()
        if term == "pilates":
            trends.setdefault(row["ano"], {})["pilates"] = row["indice_medio"]
        elif term == "home office":
            trends.setdefault(row["ano"], {})["home_office"] = row["indice_medio"]
        elif term == "atividade física" or term == "atividade fisica":
            trends.setdefault(row["ano"], {})["atividade_fisica"] = row["indice_medio"]

    years = sorted(set(activity) | set(home_office) | set(trends))
    output = []
    for year in years:
        output.append(
            {
                "periodo": _period(year),
                "ano": year,
                "percentual_atividade_fisica": activity.get(year, ""),
                "percentual_home_office": home_office.get(year, ""),
                "indice_interesse_pilates": trends.get(year, {}).get("pilates", ""),
                "indice_interesse_home_office": trends.get(year, {}).get("home_office", ""),
                "indice_interesse_atividade_fisica": trends.get(year, {}).get(
                    "atividade_fisica", ""
                ),
            }
        )
    return output, fields


def _pearson(pairs):
    values = [(x, y) for x, y in pairs if x is not None and y is not None]
    if len(values) < 2:
        return None
    mean_x = sum(x for x, _ in values) / len(values)
    mean_y = sum(y for _, y in values) / len(values)
    numerator = sum((x - mean_x) * (y - mean_y) for x, y in values)
    denominator_x = sum((x - mean_x) ** 2 for x, _ in values)
    denominator_y = sum((y - mean_y) ** 2 for _, y in values)
    if denominator_x == 0 or denominator_y == 0:
        return None
    return numerator / ((denominator_x * denominator_y) ** 0.5)


def _metrics_gold(rows):
    fields = [
        "correlacao_atividade_fisica_pilates",
        "correlacao_home_office_pilates",
        "correlacao_atividade_fisica_home_office",
        "ultimo_ano",
        "ultima_prevalencia_atividade_fisica_pct",
        "ultimo_percentual_home_office",
        "ultimo_indice_interesse_pilates",
        "primeiro_ano_pilates",
        "variacao_indice_pilates_pct",
        "fonte",
    ]
    pairs_activity = []
    pairs_home_office = []
    pairs_cross = []
    pilates_points = []
    parsed = []
    for row in rows:
        year = parse_int(row.get("ano"))
        parsed.append(
            {
                "ano": year,
                "atividade": parse_number(row.get("percentual_atividade_fisica")),
                "home_office": parse_number(row.get("percentual_home_office")),
                "pilates": parse_number(row.get("indice_interesse_pilates")),
            }
        )
        pairs_activity.append(
            (parse_number(row.get("percentual_atividade_fisica")), parse_number(row.get("indice_interesse_pilates")))
        )
        pairs_home_office.append(
            (parse_number(row.get("percentual_home_office")), parse_number(row.get("indice_interesse_pilates")))
        )
        pairs_cross.append(
            (parse_number(row.get("percentual_atividade_fisica")), parse_number(row.get("percentual_home_office")))
        )
        if year is not None:
            value = parse_number(row.get("indice_interesse_pilates"))
            if value is not None:
                pilates_points.append((year, value))

    def latest_with(field):
        return max(
            (item for item in parsed if item["ano"] is not None and item[field] is not None),
            key=lambda item: item["ano"],
            default={},
        )

    latest_activity = latest_with("atividade")
    latest_home_office = latest_with("home_office")
    latest_pilates = latest_with("pilates")
    variation = None
    if len(pilates_points) >= 2:
        first_year, first_value = min(pilates_points)
        last_year, last_value = max(pilates_points)
        if first_value:
            variation = 100 * (last_value - first_value) / first_value

    output = [
        {
            "correlacao_atividade_fisica_pilates": _pearson(pairs_activity),
            "correlacao_home_office_pilates": _pearson(pairs_home_office),
            "correlacao_atividade_fisica_home_office": _pearson(pairs_cross),
            "ultimo_ano": latest_pilates.get("ano", ""),
            "ultima_prevalencia_atividade_fisica_pct": latest_activity.get("atividade", ""),
            "ultimo_percentual_home_office": latest_home_office.get("home_office", ""),
            "ultimo_indice_interesse_pilates": latest_pilates.get("pilates", ""),
            "primeiro_ano_pilates": min(pilates_points)[0] if pilates_points else "",
            "variacao_indice_pilates_pct": variation,
            "fonte": "camada gold infra-pilates",
        }
    ]
    return output, fields


def lambda_handler(event, context):
    try:
        source_bucket = env("SOURCE_BUCKET", required=True)
        target_bucket = env("TARGET_BUCKET", required=True)
        source_prefix = normalize_prefix(env("SOURCE_PREFIX", ""))
        target_prefix = normalize_prefix(env("TARGET_PREFIX", "analytics/csv/"))

        with tempfile.TemporaryDirectory() as temp_dir:
            vigitel_rows = _read_rows(
                source_bucket,
                _find_object(source_bucket, source_prefix + "vigitel/", ".csv"),
                temp_dir,
                "silver-vigitel.csv",
            )
            sidra_rows = _read_rows(
                source_bucket,
                _find_object(source_bucket, source_prefix + "sidra/", ".csv"),
                temp_dir,
                "silver-sidra.csv",
            )
            trends_rows = _read_rows(
                source_bucket,
                _find_object(
                    source_bucket,
                    source_prefix + "google_trends/",
                    "interesse-busca.csv",
                ),
                temp_dir,
                "silver-trends.csv",
            )
            weekly_rows = _read_rows(
                source_bucket,
                _find_object(
                    source_bucket,
                    source_prefix + "google_trends/",
                    "interesse-semanal.csv",
                ),
                temp_dir,
                "silver-trends-semanal.csv",
            )
            related_rows = _read_rows(
                source_bucket,
                _find_object(
                    source_bucket,
                    source_prefix + "google_trends/",
                    "termos-relacionados.csv",
                ),
                temp_dir,
                "silver-related.csv",
            )

            vigitel_gold, vigitel_fields = _vigitel_gold(vigitel_rows)
            sidra_gold, sidra_fields = _sidra_gold(sidra_rows)
            trends_gold, trends_fields = _trends_gold(trends_rows)
            insights_gold, insights_fields = _insights_gold(vigitel_gold, sidra_gold, trends_gold)
            metrics_gold, metrics_fields = _metrics_gold(insights_gold)

            outputs = [
                ("vigitel-atividade-fisica-por-ano.csv", vigitel_gold, vigitel_fields),
                ("sidra-home-office-por-ano.csv", sidra_gold, sidra_fields),
                ("google-trends-interesse-por-ano.csv", trends_gold, trends_fields),
                (
                    "google-trends-interesse-mensal.csv",
                    trends_rows,
                    ["data", "ano", "termo", "indice_busca", "resolucao", "geo", "parcial"],
                ),
                (
                    "google-trends-interesse-semanal.csv",
                    weekly_rows,
                    ["data", "ano", "termo", "indice_busca", "resolucao", "geo", "parcial"],
                ),
                ("pilates-insights.csv", insights_gold, insights_fields),
                ("dashboard-metricas.csv", metrics_gold, metrics_fields),
                (
                    "google-trends-termos-relacionados.csv",
                    related_rows,
                    ["termo", "tipo", "consulta_relacionada", "valor", "valor_formatado", "geo"],
                ),
            ]

            results = []
            for file_name, rows, fields in outputs:
                path = os.path.join(temp_dir, file_name)
                write_csv(rows, path, fields)
                folder = file_name.removesuffix(".csv")
                key = upload_file(path, target_bucket, target_prefix + folder + "/" + file_name)
                results.append({"objeto": key, "linhas": len(rows)})

        return {
            "statusCode": 200,
            "body": json.dumps(results, ensure_ascii=False),
        }

    except Exception as error:
        return {
            "statusCode": 500,
            "body": str(error),
        }
