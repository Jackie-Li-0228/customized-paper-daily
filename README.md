# Customized Paper Daily

Project-aware paper discovery workspace for research iteration.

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

## What It Does

### Project-aware retrieval

Each project stores:

- a main goal
- main topics
- side topics
- negative topics

The system uses that profile to:

- expand search queries
- collect candidate papers
- deduplicate repeated results
- rerank candidates into project-specific recommendations

### Recommendation workspace

The main UI is split into two parallel views:

- `Recommendations`: new papers to review
- `Paper Library`: papers you have already handled

Recommendation cards can include:

- title
- exact date when available
- author list
- source
- venue / journal metadata
- CCF metadata when matched
- presentation type when recoverable
- direct paper link
- AlphaXiv link for arXiv papers

### Paper handling workflow

The app separates two concepts:

- `starred`: whether a paper is worth keeping around
- `status`: whether it is still new, already read, or rejected

This allows combinations such as:

- starred + new
- starred + already read
- starred + rejected

### Assistant side panel

The right-side assistant can:

- discuss the current project
- reason over the papers already found
- answer questions about gaps, reading order, or next steps
- accept slash commands for direct actions

Normal natural language defaults to conversation mode.
Slash commands are reserved for explicit actions.

## Current Capabilities

- project creation and topic management
- automatic project loading from the selector
- recommendation refresh with progress UI
- paper library filtering and search
- markdown + LaTeX rendering in assistant messages
- slash command autocomplete in the assistant input
- metadata backfill for dates / venue details
- strict citation-backfill scaffolding

## Quick Start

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

## Main Workflow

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

## Data Notes

### Dates

- arXiv dates are preferred when available
- OpenAlex dates may reflect publisher scheduling and can be in the future
- future OpenAlex dates are shown as `scheduled: YYYY-MM-DD`

### Venue metadata

- repository sources are not treated as conference or journal venues
- `arXiv (Cornell University)` / `ArXiv.org` are intentionally not shown as venue names

### Citation sorting

The UI currently exposes sorting by:

- score
- date

Citation backfill infrastructure exists internally, but citation-based ranking is intentionally not exposed as a primary feature yet because the external provider layer still needs stabilization.

## Project Structure

```text
app/
  agents/          assistant runtime
  api/             FastAPI routes
  db/              models and SQLite bootstrap
  services/        retrieval, reranking, metadata, backfill logic
  web/             single-page frontend
tests/             regression and smoke coverage
```

## Quality Bar

Current automated verification:

```bash
pytest
```

The project has regression coverage for:

- deduplication
- query expansion
- metadata parsing
- recommendation visibility rules
- assistant request behavior
- web entry points

## Current Boundaries

This app is already useful for day-to-day paper triage, but a few things remain intentionally conservative:

- citation enrichment is strict and fails closed
- external provider quality still depends on live network conditions
- metadata completeness varies by source
- no heavy frontend framework or background worker stack yet

## License / Usage

No explicit license file is included yet. Add one before wider redistribution.
