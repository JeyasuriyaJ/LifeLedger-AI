"""Local-only integration fixture. All credentials and documents are disposable."""
import os
import secrets
import subprocess
import sys
import time
import urllib.request
from pathlib import Path
from contextlib import ExitStack

ROOT = Path(__file__).resolve().parents[1]


def pdf(text):
    stream = f"BT /F1 12 Tf 30 160 Td ({text}) Tj ET".encode()
    objects = [b"<< /Type /Catalog /Pages 2 0 R >>", b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
               b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 200 200] /Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>",
               b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
               b"<< /Length %d >>\nstream\n"%len(stream)+stream+b"\nendstream"]
    out = bytearray(b"%PDF-1.4\n")
    offsets = [0]
    for i,obj in enumerate(objects,1):
        offsets.append(len(out))
        out.extend(f"{i} 0 obj\n".encode()+obj+b"\nendobj\n")
    xref = len(out)
    out.extend(f"xref\n0 6\n0000000000 65535 f \n".encode())
    for offset in offsets[1:]:
        out.extend(f"{offset:010} 00000 n \n".encode())
    out.extend(f"trailer\n<< /Root 1 0 R /Size 6 >>\nstartxref\n{xref}\n%%EOF".encode())
    return bytes(out)


def services():
    stack = ExitStack()
    env = dict(os.environ, S3_ENDPOINT="http://127.0.0.1:18185", S3_ACCESS_KEY=secrets.token_hex(12),
               S3_SECRET_KEY=secrets.token_hex(24), S3_BUCKET="ledger-acceptance",
               AI_SERVICE_URL="http://127.0.0.1:18186", INTERNAL_TOKEN=secrets.token_urlsafe(32),
               OCR_PROVIDER="pdf-text",AI_PROVIDER="local-evidence",EXTRACTION_INTERVAL_MS="300")
    moto_python=os.environ.get("MOTO_PYTHON",sys.executable)
    try:
        for command,cwd,url in [
            ([moto_python,"-m","moto.server","-H","127.0.0.1","-p","18185"],ROOT,env["S3_ENDPOINT"]),
            ([sys.executable,"-m","uvicorn","service:app","--host","127.0.0.1","--port","18186"],ROOT/"ai-service",env["AI_SERVICE_URL"])]:
            process=subprocess.Popen(command,cwd=cwd,env=env,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
            stack.callback(process.wait,15)
            stack.callback(process.terminate)
            for _ in range(100):
                if process.poll() is not None:
                    raise RuntimeError("Fixture failed to start: "+command[2])
                try:
                    urllib.request.urlopen(url,timeout=1).close()
                    break
                except urllib.error.HTTPError:
                    break
                except OSError:
                    time.sleep(.1)
            else:
                raise RuntimeError("Timed out starting test fixture")
        subprocess.run([moto_python,"-c","import boto3,os; boto3.client('s3',endpoint_url=os.environ['S3_ENDPOINT'],region_name='us-east-1',aws_access_key_id=os.environ['S3_ACCESS_KEY'],aws_secret_access_key=os.environ['S3_SECRET_KEY']).create_bucket(Bucket=os.environ['S3_BUCKET'])"],env=env,check=True)
        from unittest.mock import patch
        stack.enter_context(patch.dict(os.environ,env))
        return stack
    except Exception:
        stack.close()
        raise

