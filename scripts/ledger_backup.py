"""Encrypted logical backup and isolated restore of the LifeLedger database and completed originals."""
import argparse
from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import uuid
import zipfile

import boto3
from botocore.config import Config

ORIGINALS = """SELECT json_build_object('key',object_key,'size',size_bytes,'sha256',content_hash,
    'mime',mime_type)::text FROM documents WHERE content_hash IS NOT NULL ORDER BY object_key;"""
CHUNK = 1024 * 1024


def storage():
    return boto3.client("s3", endpoint_url=os.environ["S3_ENDPOINT"],
                        aws_access_key_id=os.environ["S3_ACCESS_KEY"],
                        aws_secret_access_key=os.environ["S3_SECRET_KEY"],
                        region_name="us-east-1", config=Config(s3={"addressing_style":"path"}))


def pg(args, tool, *params):
    if args.compose_project:
        return ["docker", "compose", "-p", args.compose_project, "exec", "-T", "db",
                tool, "-U", os.environ.get("PGUSER", "lifeledger"), *params]
    return [tool, *params]


def copy_original(source, target, record):
    digest = hashlib.sha256()
    size = 0
    while block := source.read(CHUNK):
        digest.update(block)
        size += len(block)
        if target is not None:
            target.write(block)
    if size != record["size"] or digest.hexdigest() != record["sha256"]:
        raise ValueError("Original differs from the database checksum")


def write_snapshot(args, archive):
    client = storage()
    # The open read-only transaction pins the snapshot used by both the dump and document inventory.
    with subprocess.Popen(pg(args, "psql", "-XqAt", "-v", "ON_ERROR_STOP=1", "-d", args.database),
                          stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True,
                          encoding="utf-8", env=dict(os.environ, PGCLIENTENCODING="UTF8")) as sql:
        try:
            sql.stdin.write("BEGIN ISOLATION LEVEL REPEATABLE READ READ ONLY;\nSELECT pg_export_snapshot();\n")
            sql.stdin.flush()
            snapshot = sql.stdout.readline().strip()
            if not re.fullmatch(r"[0-9A-Fa-f-]+", snapshot):
                raise ValueError("PostgreSQL could not export a snapshot")
            command = pg(args, "pg_dump", "-Fc", "--no-owner", "--no-acl", "--snapshot", snapshot, "-d", args.database)
            with subprocess.Popen(command, stdout=subprocess.PIPE) as dump:
                try:
                    with archive.open("ledger.dump", "w", force_zip64=True) as entry:
                        shutil.copyfileobj(dump.stdout, entry, CHUNK)
                finally:
                    dump.stdout.close()
                if dump.wait():
                    raise RuntimeError("PostgreSQL dump failed")
            sql.stdin.write(ORIGINALS + "\nCOMMIT;\n")
            sql.stdin.close()
            records = [json.loads(line) for line in sql.stdout]
            if sql.wait():
                raise RuntimeError("Could not read document inventory")
        finally:
            if not sql.stdin.closed:
                sql.stdin.close()
            sql.stdout.close()
    for index, record in enumerate(records):
        response = client.get_object(Bucket=args.bucket, Key=record["key"])
        with response["Body"] as body, archive.open(f"originals/{index}", "w", force_zip64=True) as target:
            copy_original(body, target, record)
    archive.writestr("manifest.json", json.dumps({"version":1, "originals":records}))
    return len(records)


class ZipPipe:
    """Let ZipFile count bytes written. Windows pipe handles can report an offset of zero."""
    def __init__(self, stream):
        self.stream = stream

    def write(self, data):
        return self.stream.write(data)

    def flush(self):
        self.stream.flush()


@contextmanager
def new_archive(destination):
    if destination.exists():
        raise FileExistsError(destination)
    output = tempfile.NamedTemporaryFile(dir=destination.parent, prefix=".ledger-backup-", delete=False)
    partial = Path(output.name)
    try:
        with output:
            yield output
            output.flush()
            os.fsync(output.fileno())
        if os.name == "nt":
            os.rename(partial, destination)
        else:
            os.link(partial, destination)
    finally:
        partial.unlink(missing_ok=True)


def backup(args):
    if not re.fullmatch(r"(?:[0-9a-fA-F]{40}|[0-9a-fA-F]{64})", args.recipient):
        raise ValueError("Supply the full fingerprint of the backup recipient")
    with new_archive(args.archive) as output:
        command = ["gpg", "--batch", "--trust-model", "always", "--recipient", args.recipient,
                   "--compress-algo", "none", "--encrypt", "--output", "-"]
        with subprocess.Popen(command, stdin=subprocess.PIPE, stdout=output) as gpg:
            try:
                with zipfile.ZipFile(ZipPipe(gpg.stdin), "w") as archive:
                    count = write_snapshot(args, archive)
            finally:
                gpg.stdin.close()
            if gpg.wait():
                raise RuntimeError("Archive encryption failed")
    print(f"Backed up the ledger and {count} completed originals.")


def restore(args):
    # Only expose the destination names after all content passes verification.
    suffix = uuid.uuid4().hex
    database = "lifeledger_restore_" + suffix
    bucket = "lifeledger-restore-" + suffix
    with tempfile.TemporaryFile(dir=args.scratch) as plain, args.archive.open("rb") as encrypted:
        subprocess.run(["gpg", "--batch", "--decrypt", "--output", "-"], stdin=encrypted,
                       stdout=plain, check=True)
        plain.seek(0)
        with zipfile.ZipFile(plain) as archive:
            manifest = json.loads(archive.read("manifest.json"))
            if manifest.get("version") != 1:
                raise ValueError("Unsupported backup version")
            rows = manifest["originals"]
            for index, row in enumerate(rows):
                with archive.open(f"originals/{index}") as original:
                    copy_original(original, None, row)
            if archive.testzip() is not None:
                raise ValueError("Backup member checksum failed")
            client = storage()
            subprocess.run(pg(args, "createdb", "--template=template0", database), check=True)
            print(f"Restoring to database {database} and bucket {bucket}", flush=True)
            client.create_bucket(Bucket=bucket)
            for index, row in enumerate(rows):
                with archive.open(f"originals/{index}") as original:
                    client.upload_fileobj(original, bucket, row["key"], ExtraArgs={"ContentType":row["mime"]})
                stored = client.get_object(Bucket=bucket, Key=row["key"])
                with stored["Body"] as body:
                    copy_original(body, None, row)
            command = pg(args, "pg_restore", "--no-owner", "--no-acl", "--single-transaction", "-d", database)
            with subprocess.Popen(command, stdin=subprocess.PIPE) as process:
                try:
                    with archive.open("ledger.dump") as dump:
                        shutil.copyfileobj(dump, process.stdin, CHUNK)
                finally:
                    process.stdin.close()
                if process.wait():
                    raise RuntimeError("Database restore failed")
    print(json.dumps({"database":database, "bucket":bucket, "originals":len(rows)}))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--compose-project", help="Run PostgreSQL tools in this local Compose project's db service")
    commands = parser.add_subparsers(dest="action", required=True)
    save = commands.add_parser("backup")
    save.add_argument("archive", type=Path)
    save.add_argument("--database", default="lifeledger")
    save.add_argument("--bucket", default="lifeledger")
    save.add_argument("--recipient", required=True)
    recover = commands.add_parser("restore")
    recover.add_argument("archive", type=Path)
    recover.add_argument("--scratch", type=Path, required=True, help="Private temporary directory for decrypted data")
    args = parser.parse_args()
    (backup if args.action == "backup" else restore)(args)


if __name__ == "__main__":
    main()
