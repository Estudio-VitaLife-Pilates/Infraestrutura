import os
import shutil
import tempfile
import zipfile
from pathlib import PurePosixPath
from urllib.parse import urlparse

import urllib.request

from common import env, normalize_prefix, s3


DEFAULT_FILE_URL = "https://svs.aids.gov.br/daent/cgdnt/vigitel/vigitel-2006-2024-peso-rake-csv.zip"


def lambda_handler(event, context):
    try:
        bucket_name = env("BUCKET_NAME", required=True)
        file_url = env("FILE_URL", DEFAULT_FILE_URL)
        prefix_base = normalize_prefix(env("PREFIX_BASE", "vigitel/"))
        url_file_name = PurePosixPath(urlparse(file_url).path).name
        file_name = env("FILE_NAME", url_file_name or "download")
        timeout = int(env("DOWNLOAD_TIMEOUT", "600"))

        with tempfile.TemporaryDirectory() as temp_dir:
            raw_path = os.path.join(temp_dir, file_name)

            with urllib.request.urlopen(file_url, timeout=timeout) as response:
                with open(raw_path, "wb") as target:
                    shutil.copyfileobj(response, target)

            if zipfile.is_zipfile(raw_path):
                s3.upload_file(raw_path, bucket_name, prefix_base + "zip/" + file_name)

                with zipfile.ZipFile(raw_path) as archive:
                    csv_files = [
                        member
                        for member in archive.infolist()
                        if not member.is_dir() and member.filename.lower().endswith(".csv")
                    ]

                    if len(csv_files) != 1:
                        raise ValueError(
                            f"Esperado exatamente um CSV no ZIP; encontrados {len(csv_files)}."
                        )

                    csv_member = csv_files[0]
                    csv_name = PurePosixPath(csv_member.filename).name
                    csv_path = os.path.join(temp_dir, "extracted.csv")

                    with archive.open(csv_member) as source, open(csv_path, "wb") as target:
                        shutil.copyfileobj(source, target)

                    s3.upload_file(csv_path, bucket_name, prefix_base + "csv/" + csv_name)

                return {
                    "statusCode": 200,
                    "body": f"Arquivos {file_name} e {csv_name} salvos com sucesso no S3.",
                }

            s3.upload_file(raw_path, bucket_name, prefix_base + "raw/" + file_name)
            return {
                "statusCode": 200,
                "body": f"Arquivo {file_name} salvo com sucesso no S3.",
            }

    except Exception as error:
        return {
            "statusCode": 500,
            "body": str(error),
        }
