import base64
import json
import mimetypes
import os
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

BASE_DIR = Path(__file__).parent.parent
DEFAULT_ENV_FILES = [BASE_DIR / ".env"]


class GlmOcrConfigError(RuntimeError):
    pass


def _load_env_file(path: Path) -> dict[str, str]:
    values: dict[str, str] = {}
    if not path.exists():
        return values
    for raw_line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        values[key.strip()] = value.strip().strip('"').strip("'")
    return values


def resolve_config() -> tuple[str, str, str]:
    env_values: dict[str, str] = {}
    for env_file in DEFAULT_ENV_FILES:
        env_values.update(_load_env_file(env_file))

    api_key = (
        os.getenv("GLM_OCR_API_KEY")
        or os.getenv("GLM_API_KEY")
        or env_values.get("GLM_OCR_API_KEY")
        or env_values.get("GLM_API_KEY")
        or ""
    )
    base_url = (
        os.getenv("GLM_OCR_BASE_URL")
        or env_values.get("GLM_OCR_BASE_URL")
        or "https://open.bigmodel.cn/api/paas/v4"
    ).rstrip("/")
    model = os.getenv("GLM_OCR_MODEL") or env_values.get("GLM_OCR_MODEL") or "glm-ocr"

    if not api_key:
        raise GlmOcrConfigError("未找到 GLM_OCR_API_KEY。请在 .env 文件中配置。")
    return api_key, base_url, model


def status() -> dict[str, Any]:
    try:
        _, base_url, model = resolve_config()
        return {"available": True, "model": model, "base_url": base_url}
    except GlmOcrConfigError as exc:
        return {"available": False, "model": "glm-ocr", "base_url": "", "detail": str(exc)}


def _build_data_url(input_path: Path) -> str:
    mime = mimetypes.guess_type(input_path.name)[0] or "application/pdf"
    data = base64.b64encode(input_path.read_bytes()).decode("ascii")
    return f"data:{mime};base64,{data}"


def call_glm_ocr(input_path: Path, output_dir: Path, timeout: int = 180) -> dict[str, Any]:
    api_key, base_url, model = resolve_config()
    output_dir.mkdir(parents=True, exist_ok=True)

    body = json.dumps({"model": model, "file": _build_data_url(input_path)}, ensure_ascii=False).encode("utf-8")
    request = urllib.request.Request(
        f"{base_url}/layout_parsing",
        data=body,
        method="POST",
        headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
    )

    started = time.perf_counter()
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            response_body = response.read()
            status_code = response.status
    except urllib.error.HTTPError as exc:
        error_text = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"GLM-OCR HTTP {exc.code}: {error_text[:1000]}") from exc

    elapsed = time.perf_counter() - started
    data = json.loads(response_body.decode("utf-8"))
    if data.get("error"):
        raise RuntimeError(f"GLM-OCR API error: {json.dumps(data['error'], ensure_ascii=False)[:500]}")

    stem = input_path.stem
    md_path = output_dir / f"{stem}-glm.md"
    markdown = str(data.get("md_results") or "").strip()
    md_path.write_text(markdown + ("\n" if markdown else ""), encoding="utf-8")

    return {
        "markdown": markdown,
        "metrics": {
            "model": model,
            "elapsed_seconds": round(elapsed, 3),
            "markdown_chars": len(markdown),
            "output": str(md_path),
            "status": status_code,
        },
    }
