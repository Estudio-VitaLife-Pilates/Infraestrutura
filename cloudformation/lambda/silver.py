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


def _sufficient_leisure_activity(row):
    year = parse_int(row.get("ano"))
    if year is None:
        return None, ""

    if year <= 2011:
        value = parse_number(row.get("atilaz"))
        return (value if value in {0, 1} else None), "atilaz"

    if year <= 2022:
        value = parse_number(row.get("ativo_livre"))
        return (value if value in {0, 1} else None), "ativo_livre"

    score = parse_number(row.get("ati_livre_2023"))
    if score is None:
        return None, "ati_livre_2023"
    return (1 if score >= 150 else 0), "ati_livre_2023"


def _vigitel_silver(source_bucket, source_key, target_bucket, target_prefix):
    with tempfile.TemporaryDirectory() as temp_dir:
        local_path = download_object(source_bucket, source_key, os.path.join(temp_dir, "vigitel.csv"))
        output_path = os.path.join(temp_dir, "vigitel-atividade-fisica.csv")
        fieldnames = [
            "ano",
            "cidade",
            "sexo",
            "idade",
            "fesc",
            "pesorake2025",
            "suficiente_lazer",
            "origem_indicador",
            "inativo",
            "inativo_2023",
            "obesid",
            "fumante",
            "q75",
            "q76",
        ]
        count = 0
        with open(output_path, "w", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=fieldnames)
            writer.writeheader()
            for row in read_csv_rows(local_path, encoding="latin-1"):
                sufficient, origin = _sufficient_leisure_activity(row)
                if sufficient is None:
                    continue
                writer.writerow(
                    {
                        "ano": row.get("ano", ""),
                        "cidade": row.get("cidade", ""),
                        "sexo": row.get("q7", ""),
                        "idade": row.get("q6", ""),
                        "fesc": row.get("fesc", ""),
                        "pesorake2025": row.get("pesorake2025", ""),
                        "suficiente_lazer": int(sufficient),
                        "origem_indicador": origin,
                        "inativo": row.get("inativo", ""),
                        "inativo_2023": row.get("inativo_2023", ""),
                        "obesid": row.get("obesid", ""),
                        "fumante": row.get("fumante", ""),
                        "q75": row.get("q75", ""),
                        "q76": row.get("q76", ""),
                    }
                )
                count += 1
        key = upload_file(
            output_path,
            target_bucket,
            target_prefix + "vigitel/atividade-fisica.csv",
        )
        return key, count


def _sidra_silver(source_bucket, source_key, target_bucket, target_prefix):
    with tempfile.TemporaryDirectory() as temp_dir:
        local_path = download_object(source_bucket, source_key, os.path.join(temp_dir, "sidra.json"))
        with open(local_path, encoding="utf-8") as handle:
            payload = json.load(handle)

        variable_code = env("SIDRA_VARIABLE_CODE", "10443")
        sex_code = env("SIDRA_SEX_CODE", "6794")
        workplace_code = env("SIDRA_WORKPLACE_CODE", "48059")
        fieldnames = [
            "ano",
            "sexo",
            "local_trabalho",
            "percentual",
            "unidade",
            "variavel_codigo",
            "variavel_descricao",
            "fonte",
        ]
        rows = []
        for item in payload[1:]:
            if item.get("D2C") != variable_code:
                continue
            if item.get("D4C") != sex_code:
                continue
            if item.get("D5C") != workplace_code:
                continue
            value = parse_number(item.get("V"))
            if value is None:
                continue
            rows.append(
                {
                    "ano": item.get("D3C", ""),
                    "sexo": item.get("D4N", ""),
                    "local_trabalho": item.get("D5N", ""),
                    "percentual": value,
                    "unidade": item.get("MN", ""),
                    "variavel_codigo": item.get("D2C", ""),
                    "variavel_descricao": item.get("D2N", ""),
                    "fonte": "SIDRA/IBGE tabela 7236",
                }
            )

        output_path = os.path.join(temp_dir, "sidra-home-office.csv")
        write_csv(rows, output_path, fieldnames)
        key = upload_file(
            output_path,
            target_bucket,
            target_prefix + "sidra/home-office.csv",
        )
        return key, len(rows)


def _trends_timeline_silver(
    source_bucket, source_key, target_bucket, target_prefix, output_name="interesse-busca.csv"
):
    fieldnames = ["data", "ano", "termo", "indice_busca", "resolucao", "geo", "parcial"]
    with tempfile.TemporaryDirectory() as temp_dir:
        local_path = download_object(source_bucket, source_key, os.path.join(temp_dir, "trends.csv"))
        source_rows = list(read_csv_rows(local_path))
        if not source_rows:
            return None, 0

        source_fields = set(source_rows[0].keys())
        rows = []
        if {"termo", "indice_busca"}.issubset(source_fields):
            for row in source_rows:
                date = row.get("data") or row.get("date") or ""
                rows.append(
                    {
                        "data": date,
                        "ano": row.get("ano") or date[:4],
                        "termo": row.get("termo", ""),
                        "indice_busca": parse_number(row.get("indice_busca")),
                        "resolucao": row.get("resolucao", ""),
                        "geo": row.get("geo", ""),
                        "parcial": row.get("parcial", "false"),
                    }
                )
        else:
            date_fields = {"date", "data", "dia", "semana", "time"}
            for row in source_rows:
                date = next((row[name] for name in date_fields if name in row), "")
                for term, value in row.items():
                    if term in date_fields or term.lower() == "ispartial":
                        continue
                    index = parse_number(value)
                    if index is None:
                        continue
                    rows.append(
                        {
                            "data": date,
                            "ano": date[:4],
                            "termo": term,
                            "indice_busca": index,
                            "resolucao": "",
                            "geo": env("GEO", "BR"),
                            "parcial": "false",
                        }
                    )

        output_path = os.path.join(temp_dir, "trends-timeline.csv")
        write_csv(rows, output_path, fieldnames)
        key = upload_file(
            output_path,
            target_bucket,
            target_prefix + "google_trends/" + output_name,
        )
        return key, len(rows)


def _trends_related_silver(source_bucket, source_key, target_bucket, target_prefix):
    fieldnames = ["termo", "tipo", "consulta_relacionada", "valor", "valor_formatado", "geo"]
    with tempfile.TemporaryDirectory() as temp_dir:
        local_path = download_object(source_bucket, source_key, os.path.join(temp_dir, "related.csv"))
        rows = []
        for row in read_csv_rows(local_path):
            if not row.get("consulta_relacionada"):
                continue
            rows.append({name: row.get(name, "") for name in fieldnames})
        output_path = os.path.join(temp_dir, "trends-related.csv")
        write_csv(rows, output_path, fieldnames)
        key = upload_file(
            output_path,
            target_bucket,
            target_prefix + "google_trends/termos-relacionados.csv",
        )
        return key, len(rows)


def lambda_handler(event, context):
    try:
        source_bucket = env("SOURCE_BUCKET", required=True)
        target_bucket = env("TARGET_BUCKET", required=True)
        source_prefix = normalize_prefix(env("SOURCE_PREFIX", ""))
        target_prefix = normalize_prefix(env("TARGET_PREFIX", ""))
        sources = [
            item.strip().lower()
            for item in env("SOURCES", "vigitel,sidra,google_trends").split(",")
            if item.strip()
        ]

        results = []
        skipped = []

        if "vigitel" in sources:
            key = _find_object(source_bucket, source_prefix + "vigitel/csv/", ".csv")
            if key:
                output_key, count = _vigitel_silver(source_bucket, key, target_bucket, target_prefix)
                results.append({"fonte": "vigitel", "objeto": output_key, "linhas": count})
            else:
                skipped.append("vigitel")

        if "sidra" in sources:
            key = _find_object(source_bucket, source_prefix + "sidra/raw/", ".json")
            if key:
                output_key, count = _sidra_silver(source_bucket, key, target_bucket, target_prefix)
                results.append({"fonte": "sidra", "objeto": output_key, "linhas": count})
            else:
                skipped.append("sidra")

        if "google_trends" in sources:
            key = _find_object(source_bucket, source_prefix + "google_trends/raw/", "-interesse-por-semana.csv")
            if key:
                output_key, count = _trends_timeline_silver(
                    source_bucket, key, target_bucket, target_prefix
                )
                results.append({"fonte": "google_trends", "objeto": output_key, "linhas": count})
            else:
                skipped.append("google_trends")

            weekly_key = _find_object(
                source_bucket, source_prefix + "google_trends/raw/", "-interesse-semanal.csv"
            )
            if weekly_key:
                output_key, count = _trends_timeline_silver(
                    source_bucket,
                    weekly_key,
                    target_bucket,
                    target_prefix,
                    output_name="interesse-semanal.csv",
                )
                results.append({"fonte": "google_trends_semanal", "objeto": output_key, "linhas": count})
            else:
                skipped.append("google_trends_semanal")

            related_key = _find_object(
                source_bucket, source_prefix + "google_trends/raw/", "-termos-relacionados.csv"
            )
            if related_key:
                output_key, count = _trends_related_silver(
                    source_bucket, related_key, target_bucket, target_prefix
                )
                results.append({"fonte": "google_trends_related", "objeto": output_key, "linhas": count})
            elif "google_trends" in skipped:
                skipped.append("google_trends_related")

        return {
            "statusCode": 200,
            "body": json.dumps({"processados": results, "ausentes": skipped}, ensure_ascii=False),
        }

    except Exception as error:
        return {
            "statusCode": 500,
            "body": str(error),
        }
