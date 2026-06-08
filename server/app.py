import asyncio
import os
import socket
import subprocess
import sys
import time
import traceback
import uuid
from pathlib import Path

from fastapi import BackgroundTasks, FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.responses import StreamingResponse

from server import sse as sse_manager
from server.converter_cli import convert_async_cli, engine_status, set_mineru_api_url, ENGINE_HINTS, _find_executable
from server.glm_ocr import call_glm_ocr, status as glm_ocr_status
from server.pdf_pages import PageRangeError, extract_page_range, parse_page_range

BASE_DIR = Path(__file__).parent.parent
FRONTEND_DIR = BASE_DIR / "frontend"
OUTPUT_DIR = BASE_DIR / "output"
UPLOAD_DIR = OUTPUT_DIR / "_uploads"
RANGE_DIR = OUTPUT_DIR / "_ranges"
GLM_OUTPUT_DIR = OUTPUT_DIR / "_glm"
GLM_MAX_PAGES = 15

for _d in (UPLOAD_DIR, RANGE_DIR, GLM_OUTPUT_DIR):
    _d.mkdir(parents=True, exist_ok=True)

app = FastAPI(title="pdfmark")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:7655", "http://127.0.0.1:7655"],
    allow_methods=["*"],
    allow_headers=["*"],
)
app.mount("/static", StaticFiles(directory=str(FRONTEND_DIR)), name="static")
app.mount("/output-files", StaticFiles(directory=str(OUTPUT_DIR)), name="output_files")

_mineru_api_proc: subprocess.Popen | None = None


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _start_mineru_api() -> None:
    global _mineru_api_proc
    meta = ENGINE_HINTS.get("mineru", {})
    api_cmds = [str(c) for c in meta.get("api_commands", []) if Path(c).exists()]
    if not api_cmds:
        return
    port = _free_port()
    env = {
        **os.environ,
        "NO_PROXY": "127.0.0.1,localhost",
        "no_proxy": "127.0.0.1,localhost",
        "HF_HUB_OFFLINE": "1",
        "TRANSFORMERS_OFFLINE": "1",
    }
    _mineru_api_proc = subprocess.Popen(
        [api_cmds[0], "--port", str(port)],
        env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    url = f"http://127.0.0.1:{port}"
    deadline = time.time() + 30
    while time.time() < deadline:
        try:
            import urllib.request
            urllib.request.urlopen(f"{url}/health", timeout=1)
            set_mineru_api_url(url)
            return
        except Exception:
            time.sleep(0.5)


@app.on_event("startup")
async def startup():
    import threading
    threading.Thread(target=_start_mineru_api, daemon=True).start()


@app.on_event("shutdown")
async def shutdown():
    if _mineru_api_proc:
        _mineru_api_proc.terminate()


@app.get("/", response_class=HTMLResponse)
async def index():
    return (FRONTEND_DIR / "index.html").read_text(encoding="utf-8")


@app.get("/health")
async def health():
    return {"status": "ok"}


@app.get("/engines")
async def engines():
    glm = glm_ocr_status()
    return {
        **engine_status(),
        "glm_ocr": {
            "name": "GLM-OCR",
            "available": glm["available"],
            "executable": "Zhipu API",
            "install": "在 .env 中配置 GLM_OCR_API_KEY",
            "note": "云端 OCR，适合复杂公式与难解码版式。",
            "detail": glm.get("detail", ""),
        },
    }


@app.get("/outputs/recent")
async def recent_outputs(limit: int = 20):
    n = max(1, min(limit, 100))
    files = sorted(OUTPUT_DIR.glob("*.md"), key=lambda p: p.stat().st_mtime, reverse=True)
    return {
        "items": [
            {"name": p.name, "path": str(p), "size": p.stat().st_size, "modified": p.stat().st_mtime}
            for p in files[:n]
        ]
    }


@app.post("/outputs/read")
async def read_output(body: dict):
    path = Path(str(body.get("path") or "")).expanduser()
    try:
        resolved = path.resolve()
        output_root = OUTPUT_DIR.resolve()
    except OSError as exc:
        raise HTTPException(status_code=400, detail="路径无效。") from exc
    if output_root not in resolved.parents:
        raise HTTPException(status_code=400, detail="只允许读取 output 目录内的文件。")
    if not resolved.exists() or not resolved.is_file() or resolved.suffix.lower() != ".md":
        raise HTTPException(status_code=404, detail="文件不存在。")
    return {
        "name": resolved.name,
        "path": str(resolved),
        "content": resolved.read_text(encoding="utf-8", errors="replace"),
    }


@app.post("/pdf/pagecount")
async def pdf_pagecount(file: UploadFile = File(...)):
    data = await file.read()
    try:
        from pypdf import PdfReader
        import io
        reader = PdfReader(io.BytesIO(data))
        return {"pages": len(reader.pages)}
    except Exception:
        return {"pages": None}


@app.post("/convert")
async def convert(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    engine: str = Form("docling"),
    force_ocr: bool = Form(False),
    include_images: bool = Form(False),
    output_format: str = Form("markdown"),
    output_dir: str = Form(""),
    page_start: int | None = Form(None),
    page_end: int | None = Form(None),
):
    task_id = str(uuid.uuid4())
    original_name = Path(file.filename or "document.pdf").name
    suffix = Path(original_name).suffix or ".pdf"
    safe_stem = "".join(ch if ch.isalnum() or ch in "-_." else "_" for ch in Path(original_name).stem)
    upload_path = UPLOAD_DIR / f"{task_id}_{safe_stem}{suffix}"
    upload_path.write_bytes(await file.read())

    convert_path = upload_path
    try:
        start, end = parse_page_range(page_start, page_end)
        if start is not None:
            if suffix.lower() != ".pdf":
                raise HTTPException(status_code=400, detail="页码范围仅支持 PDF 文件。")
            convert_path = extract_page_range(upload_path, RANGE_DIR, start, end)
    except PageRangeError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    out_dir = output_dir.strip() or str(OUTPUT_DIR)
    sse_manager.create_task(task_id)
    background_tasks.add_task(
        convert_async_cli,
        task_id=task_id,
        engine=engine,
        filepath=str(convert_path),
        output_format=output_format,
        output_dir=out_dir,
        include_images=include_images,
        force_ocr=force_ocr,
        push_fn=sse_manager.push,
    )
    return {"task_id": task_id}


@app.post("/glm/verify")
async def glm_verify(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    page_start: int | None = Form(None),
    page_end: int | None = Form(None),
):
    task_id = str(uuid.uuid4())
    original_name = Path(file.filename or "document.pdf").name
    suffix = Path(original_name).suffix or ".pdf"
    safe_stem = "".join(ch if ch.isalnum() or ch in "-_." else "_" for ch in Path(original_name).stem)
    upload_path = UPLOAD_DIR / f"{task_id}_{safe_stem}{suffix}"
    upload_path.write_bytes(await file.read())

    verify_path = upload_path
    try:
        start, end = parse_page_range(page_start, page_end)
        if start is not None:
            if suffix.lower() != ".pdf":
                raise HTTPException(status_code=400, detail="页码范围仅支持 PDF 文件。")
            if end - start + 1 > GLM_MAX_PAGES:
                raise HTTPException(status_code=400, detail=f"GLM OCR 每次最多 {GLM_MAX_PAGES} 页。")
            verify_path = extract_page_range(upload_path, RANGE_DIR, start, end)
    except PageRangeError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    sse_manager.create_task(task_id)
    background_tasks.add_task(_run_glm, task_id=task_id, filepath=str(verify_path), push_fn=sse_manager.push)
    return {"task_id": task_id}


async def _run_glm(task_id: str, filepath: str, push_fn):
    loop = asyncio.get_event_loop()
    try:
        await push_fn(task_id, "progress", "GLM-OCR 识别中...")
        result = await loop.run_in_executor(None, call_glm_ocr, Path(filepath), GLM_OUTPUT_DIR)
        await push_fn(task_id, "result", result["markdown"])
        await push_fn(task_id, "done", "")
    except Exception:
        await push_fn(task_id, "fail", traceback.format_exc())


@app.get("/progress/{task_id}")
async def progress(task_id: str):
    queue = sse_manager.get_queue(task_id)
    if queue is None:
        return JSONResponse({"error": "task not found"}, status_code=404)

    async def event_stream():
        while True:
            try:
                msg = await asyncio.wait_for(queue.get(), timeout=20)
            except asyncio.TimeoutError:
                yield ": keepalive\n\n"
                continue
            event = msg["event"]
            data = (msg["data"] or "").replace("\n", "\\n")
            yield f"event: {event}\ndata: {data}\n\n"
            if event in ("done", "fail"):
                sse_manager.remove_task(task_id)
                break

    return StreamingResponse(event_stream(), media_type="text/event-stream")


@app.post("/settings/glm_key")
async def set_glm_key(body: dict):
    key = str(body.get("api_key") or "").strip()
    if not key:
        raise HTTPException(status_code=400, detail="api_key 不能为空。")

    env_path = BASE_DIR / ".env"
    lines = env_path.read_text(encoding="utf-8").splitlines() if env_path.exists() else []

    updated = False
    for i, line in enumerate(lines):
        if line.startswith("GLM_OCR_API_KEY"):
            lines[i] = f"GLM_OCR_API_KEY={key}"
            updated = True
            break
    if not updated:
        lines.append(f"GLM_OCR_API_KEY={key}")

    env_path.write_text("\n".join(lines) + "\n", encoding="utf-8")

    from server.glm_ocr import status as glm_ocr_status
    return {"available": glm_ocr_status()["available"]}


@app.post("/open_folder")
async def open_folder():
    path = str(OUTPUT_DIR)
    if sys.platform == "darwin":
        subprocess.Popen(["open", path])
    elif sys.platform == "win32":
        subprocess.Popen(["explorer", path])
    else:
        subprocess.Popen(["xdg-open", path])
    return {"status": "ok"}
