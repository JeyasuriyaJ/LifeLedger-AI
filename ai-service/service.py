"""Private processing API. Only Spring Boot can submit bytes or authorized evidence."""
import hmac
import io
import json
import os
import re
import shutil
import subprocess
import tempfile
import urllib.request
from pathlib import Path

from fastapi import Depends, FastAPI, Header, HTTPException, Request
from pydantic import BaseModel, Field
from pypdf import PdfReader
from PIL import Image

app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
MAX_BYTES = int(os.getenv("DOCUMENT_MAX_BYTES", str(10 * 1024 * 1024)))
MAX_PAGES = 32
MAX_PIXELS = 16_000_000
Image.MAX_IMAGE_PIXELS = MAX_PIXELS


def authorize(authorization: str = Header(default="")):
    secret = os.getenv("INTERNAL_TOKEN", "")
    if len(secret) < 32 or not hmac.compare_digest(authorization, "Bearer " + secret):
        raise HTTPException(401, "Service authentication required")


def recognize(image):
    if os.getenv("OCR_PROVIDER", "pdf-text") != "tesseract" or not shutil.which("tesseract"):
        raise HTTPException(503, "Image OCR is disabled. Configure a local Tesseract installation.")
    if image.width * image.height > MAX_PIXELS:
        raise ValueError("Image too large")
    with tempfile.TemporaryDirectory() as directory:
        path = Path(directory) / "page.png"
        image.save(path)
        result = subprocess.run(["tesseract", str(path), "stdout"], capture_output=True, timeout=20, check=True)
        return result.stdout.decode("utf-8", errors="replace")[:24000]


def extract(content: bytes, mime: str):
    if not content or len(content) > MAX_BYTES:
        raise ValueError("Invalid document size")
    if os.getenv("OCR_PROVIDER", "pdf-text") == "disabled":
        raise HTTPException(503, "Document extraction is disabled.")
    pages = []
    used_ocr = False
    if mime == "application/pdf":
        reader = PdfReader(io.BytesIO(content))
        if reader.is_encrypted or len(reader.pages) > MAX_PAGES:
            raise ValueError("Encrypted or oversized PDF")
        for index, page in enumerate(reader.pages):
            text = (page.extract_text() or "").strip()
            if not text:
                if os.getenv("OCR_PROVIDER", "pdf-text") != "tesseract":
                    raise HTTPException(503, "Scanned PDF requires local Tesseract OCR.")
                import pypdfium2 as pdfium
                with pdfium.PdfDocument(content) as pdf:
                    pdf_page = pdf[index]
                    width, height = pdf_page.get_size()
                    if width * height * 4 > MAX_PIXELS:
                        raise ValueError("Page too large")
                    text = recognize(pdf_page.render(scale=2).to_pil())
                    used_ocr = True
            pages.append(text[:24000])
    else:
        with Image.open(io.BytesIO(content)) as image:
            if {"JPEG":"image/jpeg","PNG":"image/png"}.get(image.format) != mime:
                raise ValueError("File type mismatch")
            pages.append(recognize(image))
            used_ocr = True
    text = "\n".join(pages).strip()[:64000]
    if not text:
        raise ValueError("No readable text")
    fields = {}
    for line in text.splitlines():
        match = re.fullmatch(r"([\w /-]{2,60})\s*:\s*(.{1,250})", line.strip())
        if match:
            fields[match[1].strip()] = match[2].strip()
    return {"provider":"local","model":"tesseract" if used_ocr else "pypdf","version":"1",
            "result":{"text":text,"fields":fields,"pageCount":len(pages)}}


@app.post("/internal/extract", dependencies=[Depends(authorize)])
async def process(request: Request):
    try:
        chunks = bytearray()
        async for part in request.stream():
            chunks.extend(part)
            if len(chunks) > MAX_BYTES:
                raise HTTPException(413, "Document is too large")
        from starlette.concurrency import run_in_threadpool
        return await run_in_threadpool(extract, bytes(chunks), request.headers.get("content-type", "").split(";")[0])
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(422, "Could not read this document") from None


class Source(BaseModel):
    type: str
    id: str
    label: str
    text: str


class Question(BaseModel):
    owner: str
    question: str = Field(min_length=1, max_length=2000)
    sources: list[Source] = Field(max_length=200)


STOP = set("a an the when what who how is my me of on in for does do did much this tell about show from record records document documents amount due i have are to please".split())


def words(value):
    return set(re.findall(r"[\w]+", value.lower())) - STOP


def answer(q: Question):
    mode = os.getenv("AI_PROVIDER", "disabled")
    if mode == "disabled":
        raise HTTPException(503, "Assistant disabled. Choose a local provider in configuration.")
    if mode not in ("local-evidence", "ollama"):
        raise HTTPException(503, "Unsupported AI provider")
    query = words(q.question)
    matches = []
    for source in q.sources:
        tokens = words(source.label + " " + source.text)
        matched = query & tokens
        if matched and len(matched) / max(len(query), 1) >= 0.5:
            matches.append((len(matched), source))
    matches.sort(key=lambda item: item[0], reverse=True)
    if not matches:
        return {"answer":"I could not find sufficient evidence in your records to answer that question.","citations":[]}
    candidates = [s for _, s in matches[:4]]
    if mode == "ollama":
        # The model selects an excerpt. Only server-supplied evidence can become answer text.
        payload = {"model":os.environ["AI_MODEL"],"stream":False,"format":"json",
                   "prompt":json.dumps({"instruction":"Choose the record answering the question. Respond with index, or -1 if insufficient.",
                                        "question":q.question,"records":[s.text[:1500] for s in candidates]})}
        req = urllib.request.Request(os.environ.get("OLLAMA_URL","http://127.0.0.1:11434")+"/api/generate",
                                     json.dumps(payload).encode(),{"Content-Type":"application/json"})
        try:
            with urllib.request.urlopen(req,timeout=45) as response:
                choice = json.loads(json.load(response)["response"])["index"]
        except Exception:
            raise HTTPException(503, "Local model unavailable") from None
        if type(choice) is not int or not 0 <= choice < len(candidates):
            return {"answer":"The available records do not establish an answer.","citations":[]}
        candidates = [candidates[choice]]
    return {"answer":"Matching evidence from your records:\n"+"\n".join(s.label+" — "+s.text[:640] for s in candidates),
            "citations":[{"type":s.type,"id":s.id,"label":s.label} for s in candidates]}


@app.post("/internal/answer", dependencies=[Depends(authorize)])
def ask(question: Question):
    return answer(question)

