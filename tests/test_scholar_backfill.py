from unittest.mock import AsyncMock, patch

from app.db.models import Paper, Recommendation
from app.services.dedupe import title_hash
from app.services.scholar_backfill import (
    backfill_project_scholar_metrics,
    backfill_project_scholar_metrics_with_progress,
)
from tests.conftest import build_test_session


def test_scholar_backfill_marks_verified_author_when_paper_match_is_found():
    db = build_test_session()
    paper = Paper(
        title="Verified Scholar Match Paper",
        abstract="",
        authors="Alice Smith, Bob Lee",
        year=2025,
        publication_date="2025-01-01",
        source="arxiv",
        source_id="2501.00001",
        doi=None,
        url="https://arxiv.org/abs/2501.00001",
        title_norm_hash=title_hash("Verified Scholar Match Paper"),
    )
    db.add(paper)
    db.commit()
    db.refresh(paper)
    db.add(Recommendation(project_id=1, paper_id=paper.id, reason="r", score=1.0, status="new", starred=True))
    db.commit()

    fake_ss_paper = type(
        "SSPaper",
        (),
        {
            "title": "Verified Scholar Match Paper",
            "year": 2025,
            "authors": [
                type("A", (), {"name": "Alice Smith", "author_id": "123", "citation_count": 100, "h_index": 10})(),
                type("A", (), {"name": "Bob Lee", "author_id": "456", "citation_count": 50, "h_index": 8})(),
            ],
        },
    )()

    import asyncio

    with patch("app.services.scholar_backfill.fetch_semantic_scholar_paper", new=AsyncMock(return_value=fake_ss_paper)):
        result = asyncio.run(backfill_project_scholar_metrics(db, 1))

    db.refresh(paper)
    assert result.updated_papers == 1
    assert paper.citation_sum_verified == 150
    assert paper.verified_author_count == 2
    assert paper.citation_match_quality == "verified"


def test_scholar_backfill_degrades_to_unknown_on_lookup_error():
    db = build_test_session()
    paper = Paper(
        title="Lookup Failure Paper",
        abstract="",
        authors="Alice Smith",
        year=2025,
        publication_date="2025-01-01",
        source="arxiv",
        source_id="2501.99999",
        doi=None,
        url="https://arxiv.org/abs/2501.99999",
        title_norm_hash=title_hash("Lookup Failure Paper"),
    )
    db.add(paper)
    db.commit()
    db.refresh(paper)
    db.add(Recommendation(project_id=1, paper_id=paper.id, reason="r", score=1.0, status="new", starred=True))
    db.commit()

    import asyncio

    with patch("app.services.scholar_backfill.fetch_semantic_scholar_paper", new=AsyncMock(side_effect=RuntimeError("network down"))):
        result = asyncio.run(backfill_project_scholar_metrics(db, 1))

    db.refresh(paper)
    assert result.updated_papers == 1
    assert paper.citation_sum_verified is None
    assert paper.verified_author_count == 0
    assert paper.citation_match_quality == "unknown"


def test_scholar_backfill_reports_progress():
    db = build_test_session()
    paper = Paper(
        title="Progress Paper",
        abstract="",
        authors="Alice Smith",
        year=2025,
        publication_date="2025-01-01",
        source="arxiv",
        source_id="2501.progress",
        doi=None,
        url="https://arxiv.org/abs/2501.progress",
        title_norm_hash=title_hash("Progress Paper"),
    )
    db.add(paper)
    db.commit()
    db.refresh(paper)
    db.add(Recommendation(project_id=1, paper_id=paper.id, reason="r", score=1.0, status="new", starred=True))
    db.commit()

    fake_ss_paper = type(
        "SSPaper",
        (),
        {
            "title": "Progress Paper",
            "year": 2025,
            "authors": [type("A", (), {"name": "Alice Smith", "author_id": "123", "citation_count": 100, "h_index": 10})()],
        },
    )()
    events = []

    def progress_callback(current, total, phase, message, paper_title, author_name):
        events.append((phase, paper_title, author_name))

    import asyncio

    with patch("app.services.scholar_backfill.fetch_semantic_scholar_paper", new=AsyncMock(return_value=fake_ss_paper)):
        asyncio.run(backfill_project_scholar_metrics_with_progress(db, 1, progress_callback=progress_callback))

    assert any(event[0] == "paper" for event in events)
    assert any(event[0] == "author" for event in events)
