import asyncio
import shutil
import subprocess
import tempfile
import traceback
from pathlib import Path

BASE_DIR = Path(__file__).parent.parent


class EngineDependencyError(RuntimeError):
    pass


ENGINE_HINTS = {
    "docling": {
        "name": "Docling",
        "commands": ["docling"],
        "local_commands": [BASE_DIR / ".venvs" / "docling" / "bin" / "docling"],
        "install": "pip install docling",
        "note": "适合文字版 PDF、Office 文档、表格和结构化输出。",
    },
    "mineru": {
        "name": "MinerU",
        "commands": ["mineru", "magic-pdf"],
        "local_commands": [
            BASE_DIR / ".venvs" / "mineru" / "bin" / "mineru",
            BASE_DIR / ".venvs" / "mineru" / "bin" / "magic-pdf",
        ],
        "api_commands": [
            BASE_DIR / ".venvs" / "mineru" / "bin" / "mineru-api",
        ],
        "install": "pip install -U mineru",
        "note": "适合复杂版式、中文扫描件、图文混排和知识库预处理。",
    },
}


def _find_executable(engine: str) -> str | None:
    meta = ENGINE_HINTS[engine]
    local = next((str(cmd) for cmd in meta.get("local_commands", []) if Path(cmd).exists()), None)
    if local:
        return local
    return next((cmd for cmd in meta["commands"] if shutil.which(cmd)), None)


def engine_status():
    return {
        key: {
            "name": meta["name"],
            "available": _find_executable(key) is not None,
            "executable": _find_executable(key),
            "install": meta["install"],
            "note": meta["note"],
        }
        for key, meta in ENGINE_HINTS.items()
    }


def _ensure_command(engine: str) -> str:
    meta = ENGINE_HINTS[engine]
    exe = _find_executable(engine)
    if exe:
        return exe
    raise EngineDependencyError(
        f"{meta['name']} 未安装或命令不可用。请执行：{meta['install']}"
    )


def _read_first_output(tmp_dir: str, output_format: str) -> tuple[str, str, Path]:
    ext_map = {"markdown": ".md", "html": ".html", "json": ".json"}
    ext = ext_map.get(output_format, ".md")
    candidates = sorted(Path(tmp_dir).rglob(f"*{ext}"))
    if not candidates and output_format == "markdown":
        candidates = sorted(Path(tmp_dir).rglob("*.mmd"))
    if not candidates:
        generated = [str(p.relative_to(tmp_dir)) for p in Path(tmp_dir).rglob("*") if p.is_file()]
        raise FileNotFoundError(f"未找到 {ext} 输出文件。已生成文件：{generated[:30]}")
    out_path = candidates[0]
    return out_path.read_text(encoding="utf-8", errors="replace"), out_path.suffix, out_path


def _copy_images(md_path: Path, output_dir: str, stem: str) -> str | None:
    """将 md 文件同级的 images/ 目录复制到 output_dir/images_{stem}/，返回目录名。"""
    img_src = md_path.parent / "images"
    if not img_src.exists() or not any(img_src.iterdir()):
        return None
    dest_name = f"images_{stem}"
    dest = Path(output_dir) / dest_name
    if dest.exists():
        shutil.rmtree(dest)
    shutil.copytree(str(img_src), str(dest))
    return dest_name


def _rewrite_image_paths(content: str, images_dir_name: str) -> str:
    """把 markdown 里的相对路径 images/ 改写为可通过 HTTP 访问的绝对路径。"""
    return content.replace("images/", f"/output-files/{images_dir_name}/")


def _write_final(content: str, filepath: str, output_dir: str, suffix: str) -> str:
    out_path = Path(output_dir) / f"{Path(filepath).stem}{suffix}"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(content, encoding="utf-8")
    return str(out_path)


def _run_command(args: list[str], extra_env: dict | None = None) -> None:
    env = None
    if extra_env:
        import os
        env = {**os.environ, **extra_env}
    result = subprocess.run(args, capture_output=True, text=True, env=env)
    if result.returncode != 0:
        detail = (result.stderr or result.stdout or "").strip()
        raise RuntimeError(detail or f"命令执行失败：{' '.join(args)}")


def convert_docling(
    filepath: str,
    output_format: str,
    output_dir: str,
    include_images: bool = False,
    force_ocr: bool = False,
) -> str:
    executable = _ensure_command("docling")
    to_map = {"markdown": "md", "html": "html", "json": "json"}
    docling_format = to_map.get(output_format, "md")
    image_mode = "referenced" if include_images else "placeholder"

    with tempfile.TemporaryDirectory() as tmp_dir:
        args = [
            executable, filepath,
            "--to", docling_format,
            "--output", tmp_dir,
            "--image-export-mode", image_mode,
            "--num-threads", "2",
            "--page-batch-size", "1",
            "--device", "cpu",
        ]
        if force_ocr:
            args.extend(["--force-ocr", "--ocr-engine", "rapidocr"])
        try:
            _run_command(args)
        except RuntimeError as exc:
            if "--to" not in str(exc) and "No such option" not in str(exc):
                raise
            legacy_format = "markdown" if output_format == "markdown" else output_format
            _run_command([executable, filepath, "--format", legacy_format, "--output", tmp_dir])

        content, suffix, md_path = _read_first_output(tmp_dir, output_format)
        if include_images:
            stem = Path(filepath).stem
            images_dir_name = _copy_images(md_path, output_dir, stem)
            if images_dir_name:
                content = _rewrite_image_paths(content, images_dir_name)

    _write_final(content, filepath, output_dir, suffix)
    return content


_mineru_api_url: str | None = None


def set_mineru_api_url(url: str) -> None:
    global _mineru_api_url
    _mineru_api_url = url


def convert_mineru(filepath: str, output_format: str, output_dir: str, include_images: bool = False) -> str:
    if output_format == "html":
        raise ValueError("MinerU 当前适配器主要用于 Markdown/JSON 输出。")

    executable = _ensure_command("mineru")
    # 离线模式：模型已缓存，禁止联网检查版本；同时绕过系统代理
    no_proxy_env = {
        "NO_PROXY": "127.0.0.1,localhost",
        "no_proxy": "127.0.0.1,localhost",
        "HF_HUB_OFFLINE": "1",
        "TRANSFORMERS_OFFLINE": "1",
    }
    with tempfile.TemporaryDirectory() as tmp_dir:
        if Path(executable).name == "mineru":
            args = [executable, "-p", filepath, "-o", tmp_dir, "-b", "pipeline", "-l", "ch"]
            if _mineru_api_url:
                args = [executable, "--api-url", _mineru_api_url,
                        "-p", filepath, "-o", tmp_dir, "-b", "pipeline", "-l", "ch"]
            if include_images:
                args.extend(["--image-output", "external"])
        else:
            args = [executable, "-p", filepath, "-o", tmp_dir, "-m", "auto"]
        _run_command(args, extra_env=no_proxy_env)
        content, suffix, md_path = _read_first_output(tmp_dir, output_format)
        if include_images:
            stem = Path(filepath).stem
            images_dir_name = _copy_images(md_path, output_dir, stem)
            if images_dir_name:
                content = _rewrite_image_paths(content, images_dir_name)

    _write_final(content, filepath, output_dir, suffix)
    return content


async def convert_async_cli(
    task_id: str,
    engine: str,
    filepath: str,
    output_format: str,
    output_dir: str,
    include_images: bool = False,
    force_ocr: bool = False,
    push_fn=None,
):
    loop = asyncio.get_event_loop()
    converters = {"docling": convert_docling, "mineru": convert_mineru}
    try:
        label = ENGINE_HINTS[engine]["name"]
        await push_fn(task_id, "progress", f"{label} 转换中...")
        if engine == "docling":
            content = await loop.run_in_executor(
                None, converters[engine], filepath, output_format, output_dir, include_images, force_ocr
            )
        else:
            content = await loop.run_in_executor(
                None, converters[engine], filepath, output_format, output_dir, include_images
            )
        await push_fn(task_id, "result", content)
        await push_fn(task_id, "done", "")
    except EngineDependencyError as exc:
        await push_fn(task_id, "fail", str(exc))
    except Exception:
        await push_fn(task_id, "fail", traceback.format_exc())
