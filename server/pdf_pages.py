from pathlib import Path

from pypdf import PdfReader, PdfWriter


class PageRangeError(ValueError):
    pass


def parse_page_range(page_start: int | None, page_end: int | None) -> tuple[int | None, int | None]:
    if page_start is None and page_end is None:
        return None, None
    if page_start is not None and page_start <= 0:
        raise PageRangeError("起始页必须大于 0。")
    if page_end is not None and page_end <= 0:
        raise PageRangeError("结束页必须大于 0。")
    start = page_start or 1
    end = page_end or start
    if end < start:
        raise PageRangeError("结束页不能小于起始页。")
    return start, end


def extract_page_range(source_path: Path, target_dir: Path, page_start: int, page_end: int) -> Path:
    reader = PdfReader(str(source_path))
    total = len(reader.pages)
    if page_start > total:
        raise PageRangeError(f"起始页 {page_start} 超出 PDF 总页数 {total}。")
    if page_end > total:
        raise PageRangeError(f"结束页 {page_end} 超出 PDF 总页数 {total}。")

    writer = PdfWriter()
    for i in range(page_start - 1, page_end):
        writer.add_page(reader.pages[i])

    safe_stem = "".join(ch if ch.isalnum() or ch in "-_." else "_" for ch in source_path.stem)
    target_dir.mkdir(parents=True, exist_ok=True)
    target_path = target_dir / f"{safe_stem}_p{page_start}-{page_end}.pdf"
    with target_path.open("wb") as fh:
        writer.write(fh)
    return target_path
