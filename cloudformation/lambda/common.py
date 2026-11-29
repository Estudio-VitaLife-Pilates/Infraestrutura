import csv
import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request

import boto3


s3 = boto3.client("s3")


def env(name, default=None, required=False):
    value = os.environ.get(name, default)
    if required and not value:
        raise ValueError(f"Variável de ambiente obrigatória ausente: {name}")
    return value


def normalize_prefix(prefix):
    prefix = prefix or ""
    return prefix.strip("/") + "/" if prefix.strip("/") else ""


def latest_object(bucket, prefix, suffix=None):
    paginator = s3.get_paginator("list_objects_v2")
    candidates = []
    prefix = normalize_prefix(prefix)
    for page in paginator.paginate(Bucket=bucket, Prefix=prefix):
        for item in page.get("Contents", []):
            key = item["Key"]
            if suffix and not key.lower().endswith(suffix.lower()):
                continue
            candidates.append((item["LastModified"], key))
    if not candidates:
        raise FileNotFoundError(f"Nenhum objeto encontrado em s3://{bucket}/{prefix}")
    return max(candidates)[1]


def download_object(bucket, key, path):
    s3.download_file(bucket, key, path)
    return path


def upload_file(path, bucket, key):
    s3.upload_file(path, bucket, key)
    return key


def upload_bytes(data, bucket, key):
    s3.put_object(Body=data, Bucket=bucket, Key=key)
    return key


def write_csv(rows, path, fieldnames):
    with open(path, "w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames, extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            writer.writerow(row)
    return path


def read_csv_rows(path, encoding="utf-8"):
    with open(path, newline="", encoding=encoding) as handle:
        yield from csv.DictReader(handle)


def parse_number(value):
    if value is None:
        return None
    text = str(value).strip().replace(",", ".")
    if not text or text in {".", "777", "888", "555", "NA", "nan"}:
        return None
    try:
        return float(text)
    except ValueError:
        return None


def parse_int(value):
    number = parse_number(value)
    return int(number) if number is not None and number.is_integer() else None


def get_json(url, params=None, trim=0, method="GET", timeout=60, retries=3):
    if params:
        url = url + ("&" if "?" in url else "?") + urllib.parse.urlencode(params)

    last_error = None
    for attempt in range(retries):
        request = urllib.request.Request(
            url,
            data=b"" if method == "POST" else None,
            method=method,
            headers={
                "User-Agent": "Mozilla/5.0",
                "Accept-Language": "pt-BR,pt;q=0.9,en;q=0.8",
                "Content-Type": "application/x-www-form-urlencoded;charset=UTF-8",
            },
        )
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                content = response.read().decode("utf-8")
            return json.loads(content[trim:])
        except urllib.error.HTTPError as error:
            last_error = error
            if error.code not in {429, 500, 502, 503, 504} or attempt == retries - 1:
                raise
        except (urllib.error.URLError, TimeoutError) as error:
            last_error = error
            if attempt == retries - 1:
                raise
        time.sleep(2**attempt)
    raise last_error
