# customized-paper-daily

A FastAPI service for tracking research projects, refreshing candidate papers,
deduplicating repeated results, and generating project-aware recommendations.

## MVP scope

- Track project profile and topic preferences
- Search candidate papers from external providers
- Deduplicate papers before storing
- Score and recommend papers based on main and side topics
- Record feedback to avoid repeat recommendations
- Expose a single-agent tool surface for chat-driven workflows

## Quick start

1. Create a virtual environment.
2. Install dependencies with `pip install .[dev]`.
3. Copy `.env.example` to `.env` and fill values.
4. Start the API with `uvicorn app.main:app --reload`.

## LLM providers

The `/agent/chat` endpoint supports OpenAI-compatible backends through the
`openai` SDK. You can keep using OpenAI or point the agent layer to Zhipu.

Example `.env` values for Zhipu:

```env
LLM_PROVIDER=zhipu
LLM_API_KEY=your_zhipu_key
LLM_BASE_URL=https://open.bigmodel.cn/api/paas/v4/
LLM_MODEL=glm-4.5
```

## Next steps

- Add more providers and stronger reranking
- Plug project notes into file search
- Add a frontend or chat UI
