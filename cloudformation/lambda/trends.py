import csv
import json
import os
import tempfile
from datetime import datetime, timezone
from common import env, get_json, normalize_prefix, upload_file, upload_bytes


BASE_URL = "https://trends.google.com/trends"
EXPLORE_URL = BASE_URL + "/api/explore"
MULTILINE_URL = BASE_URL + "/api/widgetdata/multiline"
RELATED_URL = BASE_URL + "/api/widgetdata/relatedsearches"


def _keyword_from_widget(widget):
    try:
        items = widget["request"]["restriction"]["complexKeywordsRestriction"]["keyword"]
        return items[0]["value"]
    except (KeyError, IndexError, TypeError):
        return ""


def _write_csv(rows, fieldnames, path):
    with open(path, "w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def _timeline_rows(payload, keywords, geo, resolution, partial_default=False):
    timeline = payload.get("default", {}).get("timelineData", [])
    rows = []
    for point in timeline:
        timestamp = point.get("time")
        if timestamp is None:
            continue
        date = datetime.fromtimestamp(int(timestamp), tz=timezone.utc).date().isoformat()
        values = point.get("value", [])
        partials = point.get("isPartial", [])
        for index, keyword in enumerate(keywords):
            if index >= len(values):
                continue
            partial = partial_default
            if isinstance(partials, list):
                if index < len(partials):
                    partial = str(partials[index]).lower() == "true"
            elif partials is not None:
                partial = str(partials).lower() == "true"
            rows.append(
                {
                    "data": date,
                    "ano": date[:4],
                    "termo": keyword,
                    "indice_busca": values[index],
                    "resolucao": resolution,
                    "geo": geo,
                    "parcial": str(partial).lower(),
                }
            )
    return rows


def _related_rows(widget, geo):
    keyword = _keyword_from_widget(widget) or "pilates"
    params = {
        "req": json.dumps(widget["request"], ensure_ascii=False),
        "token": widget["token"],
        "tz": widget.get("tz", 0),
    }
    payload = get_json(RELATED_URL, params=params, trim=5, timeout=60)
    ranked_lists = payload.get("default", {}).get("rankedList", [])
    rows = []
    for list_index, ranked_list in enumerate(ranked_lists[:2]):
        kind = "top" if list_index == 0 else "rising"
        for item in ranked_list.get("rankedKeyword", []):
            rows.append(
                {
                    "termo": keyword,
                    "tipo": kind,
                    "consulta_relacionada": item.get("query", ""),
                    "valor": item.get("value", ""),
                    "valor_formatado": item.get("formattedValue", ""),
                    "geo": geo,
                }
            )
    return rows


def lambda_handler(event, context):
    try:
        bucket = env("BUCKET_NAME", required=True)
        prefix = normalize_prefix(env("PREFIX_BASE", "google_trends/"))
        geo = env("GEO", "BR")
        hl = env("LANG", "pt-BR")
        tz = env("TZ", "0")
        timeframe = env("TIMEFRAME", "2011-01-01 2026-11-29")
        keywords = [
            item.strip()
            for item in env("KEYWORDS", "pilates,home office,atividade física").split(",")
            if item.strip()
        ]
        if not keywords:
            raise ValueError("KEYWORDS não pode ser vazio.")

        comparison_item = [
            {"keyword": keyword, "geo": geo, "time": timeframe}
            for keyword in keywords
        ]
        request_payload = {
            "comparisonItem": comparison_item,
            "category": int(env("CATEGORY", "0")),
            "property": env("PROPERTY", ""),
        }
        explore = get_json(
            EXPLORE_URL,
            params={"hl": hl, "tz": tz, "req": json.dumps(request_payload, ensure_ascii=False)},
            trim=4,
            method="POST",
            timeout=60,
        )
        upload_bytes(
            json.dumps(explore, ensure_ascii=False).encode("utf-8"),
            bucket,
            prefix + "raw/google-trends-explore.json",
        )

        widgets = explore.get("widgets", [])
        timeseries_widget = next(
            (widget for widget in widgets if widget.get("id") == "TIMESERIES"), None
        )
        if not timeseries_widget:
            raise ValueError("Google Trends não retornou o widget TIMESERIES.")

        resolution = env("RESOLUTION") or timeseries_widget.get("request", {}).get(
            "resolution", "WEEK"
        )
        timeseries_params = {
            "req": json.dumps(timeseries_widget["request"], ensure_ascii=False),
            "token": timeseries_widget["token"],
            "tz": tz,
        }
        timeline_payload = get_json(MULTILINE_URL, params=timeseries_params, trim=5, timeout=60)
        timeline_rows = _timeline_rows(timeline_payload, keywords, geo, resolution)

        related_widgets = [
            widget for widget in widgets if "RELATED_QUERIES" in widget.get("id", "")
        ]
        related_rows = []
        for widget in related_widgets:
            related_rows.extend(_related_rows(widget, geo))

        weekly_rows = []
        weekly_warning = None
        try:
            weekly_timeframe = env("WEEKLY_TIMEFRAME", "today 5-y")
            weekly_request = {
                "comparisonItem": [
                    {"keyword": keyword, "geo": geo, "time": weekly_timeframe}
                    for keyword in keywords
                ],
                "category": int(env("CATEGORY", "0")),
                "property": env("PROPERTY", ""),
            }
            weekly_explore = get_json(
                EXPLORE_URL,
                params={"hl": hl, "tz": tz, "req": json.dumps(weekly_request, ensure_ascii=False)},
                trim=4,
                method="POST",
                timeout=60,
            )
            weekly_widget = next(
                (
                    widget
                    for widget in weekly_explore.get("widgets", [])
                    if widget.get("id") == "TIMESERIES"
                ),
                None,
            )
            if not weekly_widget:
                raise ValueError("Google Trends não retornou TIMESERIES semanal.")
            weekly_resolution = env("WEEKLY_RESOLUTION") or weekly_widget.get("request", {}).get(
                "resolution", "WEEK"
            )
            weekly_params = {
                "req": json.dumps(weekly_widget["request"], ensure_ascii=False),
                "token": weekly_widget["token"],
                "tz": tz,
            }
            weekly_payload = get_json(
                MULTILINE_URL, params=weekly_params, trim=5, timeout=60
            )
            weekly_rows = _timeline_rows(
                weekly_payload, keywords, geo, weekly_resolution, partial_default=True
            )
        except Exception as weekly_error:
            weekly_warning = str(weekly_error)

        with tempfile.TemporaryDirectory() as temp_dir:
            timeline_path = os.path.join(temp_dir, "google-trends-interesse-por-semana.csv")
            _write_csv(
                timeline_rows,
                ["data", "ano", "termo", "indice_busca", "resolucao", "geo", "parcial"],
                timeline_path,
            )
            timeline_key = upload_file(
                timeline_path,
                bucket,
                prefix + "raw/google-trends-interesse-por-semana.csv",
            )

            weekly_key = None
            if weekly_rows:
                weekly_path = os.path.join(temp_dir, "google-trends-interesse-semanal.csv")
                _write_csv(
                    weekly_rows,
                    ["data", "ano", "termo", "indice_busca", "resolucao", "geo", "parcial"],
                    weekly_path,
                )
                weekly_key = upload_file(
                    weekly_path,
                    bucket,
                    prefix + "raw/google-trends-interesse-semanal.csv",
                )

            related_path = os.path.join(temp_dir, "google-trends-termos-relacionados.csv")
            _write_csv(
                related_rows,
                ["termo", "tipo", "consulta_relacionada", "valor", "valor_formatado", "geo"],
                related_path,
            )
            related_key = upload_file(
                related_path,
                bucket,
                prefix + "raw/google-trends-termos-relacionados.csv",
            )

        weekly_message = (
            f"semanal={len(weekly_rows)} pontos em {weekly_key}"
            if weekly_key
            else f"semanal não coletada: {weekly_warning}"
        )
        return {
            "statusCode": 200,
            "body": (
                f"Coletados {len(timeline_rows)} pontos e {len(related_rows)} termos: "
                f"{timeline_key}, {related_key}. {weekly_message}."
            ),
        }

    except Exception as error:
        return {
            "statusCode": 500,
            "body": str(error),
        }
