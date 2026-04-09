# Customized Paper Daily

🧭 Project-aware paper discovery workspace for research iteration.
[中文说明](./README.zh-CN.md)

## ✨ Overview

This app helps you:

- define a research project and its topic boundaries
- continuously refresh relevant papers from external sources
- review recommendations in a dedicated workspace
- keep a handled-paper library for starred, read, and rejected papers
- inspect venue / date / author metadata when available
- chat with a project-aware assistant over the current paper set

The stack is intentionally lightweight:

- backend: FastAPI
- database: SQLite
- providers: arXiv, OpenAlex
- assistant model layer: OpenAI-compatible API

## 🧩 Core Capabilities

- project-aware paper retrieval and reranking
- recommendation review and paper library workflow
- metadata enrichment for dates, venues, and CCF information
- project-aware assistant side panel with markdown / LaTeX support

## 🚀 Quick Start

### 1. Create and activate a virtual environment

```bash
cd /Users/lixudong/github/customized-paper-daily
python3 -m venv .venv
source .venv/bin/activate
```

### 2. Install dependencies

```bash
pip install .[dev]
```

### 3. Configure environment variables

```bash
cp .env.example .env
```

Example Zhipu configuration:

```env
LLM_PROVIDER=zhipu
LLM_API_KEY=your_zhipu_key
LLM_BASE_URL=https://open.bigmodel.cn/api/paas/v4/
LLM_MODEL=glm-5.1
DATABASE_URL=sqlite:///./data/app.db
```

### 4. Run the app

```bash
uvicorn app.main:app --reload
```

Then open:

- app: `http://127.0.0.1:8000/`
- API docs: `http://127.0.0.1:8000/docs`

## 🔄 Main Workflow

### 1. Create a project

Fill in:

- project name
- main goal
- optional notes

### 2. Add topics

Use:

- `main` for core directions
- `side` for adjacent ideas worth watching
- `negative` for directions you want filtered out

### 3. Refresh recommendations

The app will:

- generate or expand search queries
- query external sources
- deduplicate results
- rerank papers into recommendations

### 4. Review papers

Inside `Recommendations` you can:

- star a paper
- mark it as already read
- reject it

Handled papers appear in `Paper Library`.

### 5. Use the assistant

Ask things like:

- "Which papers should I read first?"
- "What is missing from the current recommendation set?"
- "Suggest better side topics for this project."

Optional slash commands:

- `/profile`
- `/refresh 5`
- `/list`
- `/add-topic side "synthetic data"`
- `/help`

## 🗂️ Project Structure

```text
app/
  agents/          assistant runtime
  api/             FastAPI routes
  db/              models and SQLite bootstrap
  services/        retrieval, reranking, metadata, backfill logic
  web/             single-page frontend
tests/             regression and smoke coverage
```

## 📄 License / Usage

No explicit license file is included yet. Add one before wider redistribution.
