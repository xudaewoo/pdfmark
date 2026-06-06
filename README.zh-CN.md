# ⬡ pdfmark

**本地优先的 PDF → Markdown 转换工具，支持真正的 OCR 识别。**  
无需 API Key，无需联网，按页计费为零。全程在本机运行。

[English](README.md)

---

## 为什么选择 pdfmark？

大多数 PDF 转 Markdown 工具都有明显短板：

| 工具 | OCR 方式 | 问题 |
|------|---------|------|
| [MarkItDown](https://github.com/microsoft/markitdown)（146k ⭐） | 调用 GPT-4o Vision API | 按页收费、需要联网、文档发往云端 |
| 在线转换工具 | 云端 OCR | 同样的隐私和成本问题 |
| `pdfplumber` / `pymupdf` | 仅提取文字层 | 扫描件完全无法处理 |

**pdfmark** 在本地运行基于 ML 的 OCR 模型。安装完成后，转换 100 份 PDF 的成本是 $0，文件始终不离开你的机器。

---

## 功能特性

- **真正的本地 OCR** — Docling 和 MinerU 在设备端运行，不发起任何 API 请求
- **多引擎架构** — 针对不同文档类型选择最合适的引擎
- **中文文档支持** — MinerU 专为中英混排、复杂版式、扫描技术标准优化
- **页码范围提取** — 只转换需要的页面
- **实时进度推送** — SSE 流式进度，无需轮询
- **桌面应用 + 浏览器双模式** — 安装 pywebview 后自动弹出原生窗口，也可直接用浏览器访问 `localhost:7655`
- **可选云端兜底** — GLM-OCR 处理本地模型难以识别的页面（需配置 API Key）

---

## 引擎说明

### Docling · `pip install docling`

适合：数字原生 PDF、Word / Excel / PowerPoint、结构化表格。  
IBM 开源的文档解析器，在数字原生文档上速度快、准确率高。

### MinerU · `pip install -U mineru`

适合：扫描件、复杂中文版式、图文混排页面、知识库预处理。  
专为中文技术文档设计，能处理多栏排版、旋转文字和公式密集型页面。

### GLM-OCR *(可选，云端)*

适合：手写批注、复杂数学公式，或本地模型识别效果不佳的页面。  
使用智谱 AI 的版面解析 API，配置一次即可作为辅助引擎按需使用。

---

## 安装

### 1. 安装 pdfmark

```bash
git clone https://github.com/xudaewoo/pdfmark.git
cd pdfmark
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

### 2. 安装至少一个转换引擎

每个引擎运行在独立的虚拟环境中，避免依赖冲突（不同引擎依赖不同版本的 PyTorch 和 transformers）。

```bash
# Docling — 适合大多数 PDF 的首选引擎
python -m venv .venvs/docling
.venvs/docling/bin/pip install docling

# MinerU — 推荐用于中文文档和扫描件
python -m venv .venvs/mineru
.venvs/mineru/bin/pip install -U mineru
```

> 入门只需安装一个引擎，两者都安装可获得最佳覆盖范围。

### 3. （可选）配置 GLM-OCR

GLM-OCR 是本地模型难以处理时的云端兜底引擎（手写内容、高密度公式、低质量扫描件）。需要在[智谱 AI](https://open.bigmodel.cn/) 注册并申请免费 API Key。

**通过界面配置（推荐）：** 启动 pdfmark 后，在左侧面板找到 GLM-OCR 引擎卡片，未配置状态下卡片内直接显示输入框。粘贴 API Key 后点击 **Save**，引擎立即激活，无需重启服务。

**通过 `.env` 配置（进阶）：**

```bash
cp .env.example .env
# 编辑 .env，填写 GLM_OCR_API_KEY=你的key
```

### 4. 启动

```bash
.venv/bin/python main.py
```

浏览器访问 `http://localhost:7655`。安装了 pywebview 时会自动弹出原生桌面窗口。

---

## 工作原理

```
浏览器 / pywebview
       │
       ▼
  FastAPI 服务端（端口 7655）
       │
       ├── /convert  ──►  Docling CLI 子进程  (.venvs/docling)
       │             ──►  MinerU CLI 子进程   (.venvs/mineru)
       │
       ├── /glm/verify  ──►  智谱 AI API（可选）
       │
       └── /progress/{id}  ──►  SSE 流（实时进度）
```

每个引擎在独立子进程中运行，使用各自的 Python 环境，彻底规避 Docling 与 MinerU 共存时的依赖地狱问题。

---

## 配置说明

### GLM-OCR API Key

推荐通过界面配置，参见[安装第 3 步](#3-可选配置-glm-ocr)。

对于无界面或脚本化部署，在项目根目录创建 `.env` 文件：

```env
# GLM-OCR 引擎必填
GLM_OCR_API_KEY=你的api_key

# 可选覆盖项
# GLM_OCR_BASE_URL=https://open.bigmodel.cn/api/paas/v4
# GLM_OCR_MODEL=glm-ocr
```

也可以在启动前通过环境变量传入：

```bash
GLM_OCR_API_KEY=你的key .venv/bin/python main.py
```

---

## 与 MarkItDown 的对比

MarkItDown 在其擅长的场景下表现优秀——转换干净的数字原生 Office 文档和 PDF。如果你的 PDF 本身就有文字层，直接用它就好。

pdfmark 解决的是其他场景：

- 文字提取只返回乱码的扫描件
- 复杂多栏排版的中文技术文档
- 不能发往云端 API 的内部或保密文档
- 按页计费成本会快速累积的批量转换场景

`markitdown-ocr` 插件理论上支持 OCR，但实现方式是把每页图片发给 GPT-4o。100 页扫描件要花数美元、经历大量 API 往返。pdfmark 处理同一份文档只需本地运行相近的时间，费用为零。

---

## 环境要求

- Python 3.9+
- 至少安装一个转换引擎（Docling 或 MinerU）
- macOS / Linux / Windows（pywebview 桌面模式：macOS 和 Windows）

---

## 许可证

MIT
