# ⬡ pdfmark

**Local-first PDF → Markdown converter with real OCR.**  
No API keys. No cloud. No cost per page. Runs entirely on your machine.

[中文文档](README.zh-CN.md)

![pdfmark screenshot](docs/screenshot.png)

---

## Why pdfmark?

Most PDF-to-Markdown tools fall into one of two traps:

| Tool | OCR approach | Problem |
|------|-------------|---------|
| [MarkItDown](https://github.com/microsoft/markitdown) (146k ⭐) | Calls GPT-4o Vision API | Costs money, requires internet, sends your docs to the cloud |
| Online converters | Cloud OCR | Same privacy and cost issues |
| `pdfplumber` / `pymupdf` | Text layer extraction only | Fails completely on scanned PDFs |

**pdfmark** runs ML-based OCR locally. Once installed, converting 100 PDFs costs exactly $0 and your files never leave your machine.

---

## Features

- **True local OCR** — Docling and MinerU run on-device, no API calls
- **Multi-engine** — pick the best engine per document type
- **Chinese document support** — MinerU is tuned for mixed Chinese/English layouts, tables, and scanned technical standards
- **Page range extraction** — convert only the pages you need
- **Real-time progress** — SSE-streamed progress, no polling
- **Desktop app + browser** — opens as a native window via pywebview, or use any browser at `localhost:7655`
- **Optional cloud fallback** — GLM-OCR for pages that stump local models (requires API key)

---

## Engines

### Docling · `pip install docling`
Best for: text-layer PDFs, Word/Excel/PowerPoint, structured tables.  
IBM's open-source document parser. Fast, accurate on digital-born documents.

### MinerU · `pip install -U mineru`
Best for: scanned PDFs, complex Chinese layouts, mixed text/image pages, knowledge base preprocessing.  
Purpose-built for Chinese technical documents — handles multi-column layouts, rotated text, and formula-heavy pages that trip up other tools.

### GLM-OCR *(optional, cloud)*
Best for: pages with handwritten annotations, complex mathematical formulas, or anything the local models struggle with.  
Uses Zhipu AI's layout parsing API. Configure once, use as a spot-check engine alongside local results.

---

## Installation

### 1. Install pdfmark

```bash
git clone https://github.com/xudaewoo/pdfmark.git
cd pdfmark
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

### 2. Install at least one conversion engine

Each engine lives in its own virtual environment to avoid dependency conflicts (they pull in different versions of PyTorch, transformers, etc.).

```bash
# Docling — good starting point for most PDFs
python -m venv .venvs/docling
.venvs/docling/bin/pip install docling

# MinerU — recommended for Chinese documents and scanned files
python -m venv .venvs/mineru
.venvs/mineru/bin/pip install -U mineru
```

> You only need one engine to get started. Install both for best coverage.

### 3. (Optional) Configure GLM-OCR

GLM-OCR is a cloud fallback engine for pages that local models struggle with (handwriting, dense formulas, degraded scans). It requires a free API key from [Zhipu AI](https://open.bigmodel.cn/).

**Via the UI (recommended):** Start pdfmark, find the GLM-OCR engine card in the left panel — an API key input field appears inline. Paste your key and click **Save**. The engine activates immediately, no restart needed.

**Via `.env` (advanced):**

```bash
cp .env.example .env
# Edit .env and set GLM_OCR_API_KEY=your_key_here
```

### 4. Run

```bash
.venv/bin/python main.py
```

Opens at `http://localhost:7655`. If pywebview is installed, a native desktop window opens automatically.

---

## How it works

```
Browser / pywebview
       │
       ▼
  FastAPI server  (port 7655)
       │
       ├── /convert  ──►  Docling CLI subprocess  (.venvs/docling)
       │             ──►  MinerU CLI subprocess   (.venvs/mineru)
       │
       ├── /glm/verify  ──►  Zhipu API (optional)
       │
       └── /progress/{id}  ──►  SSE stream (real-time progress)
```

Each engine runs in an isolated subprocess with its own Python environment. This sidesteps the dependency hell that comes from trying to install Docling and MinerU in the same environment.

---

## Configuration

### GLM-OCR API key

The easiest way is through the UI — see [Installation step 3](#3-optional-configure-glm-ocr).

For headless or scripted setups, create a `.env` file in the project root:

```env
# Required for GLM-OCR engine
GLM_OCR_API_KEY=your_api_key_here

# Optional overrides
# GLM_OCR_BASE_URL=https://open.bigmodel.cn/api/paas/v4
# GLM_OCR_MODEL=glm-ocr
```

The key can also be set as an environment variable before starting the server:

```bash
GLM_OCR_API_KEY=your_key .venv/bin/python main.py
```

---

## Comparison with MarkItDown

MarkItDown is excellent for what it does — converting clean, text-layer Office and PDF files. If your PDFs are digital-born and you don't need OCR, use it.

pdfmark is for everything else:

- Scanned PDFs where text extraction returns garbage
- Chinese technical documents with complex multi-column layouts
- Documents you can't send to a cloud API (internal, confidential, or cost-sensitive)
- Batch processing where per-page API costs add up

The `markitdown-ocr` plugin technically adds OCR, but it works by sending each page image to GPT-4o. A 100-page scanned document would cost several dollars and take minutes of API round-trips. pdfmark processes the same document locally in about the same time, for free.

---

## Requirements

- Python 3.9+
- At least one conversion engine (Docling or MinerU)
- macOS / Linux / Windows (pywebview desktop mode: macOS and Windows)

---

## License

MIT
