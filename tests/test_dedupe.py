from app.db.models import Paper
from app.services.dedupe import find_existing_paper, normalize_title, title_hash
from app.models.schemas import PaperCandidate
from tests.conftest import build_test_session


def test_normalize_title_removes_case_and_punctuation():
    assert normalize_title("Test-Time Scaling: A Survey!") == "test time scaling a survey"


def test_title_hash_is_stable_for_equivalent_titles():
    assert title_hash("A Great Paper") == title_hash("a great paper")


def test_find_existing_paper_by_doi():
    db = build_test_session()
    paper = Paper(
        title="A Great Paper",
        abstract="",
        authors="Alice",
        year=2024,
        source="openalex",
        source_id="W123",
        doi="10.1000/xyz",
        url="https://example.com/paper",
        title_norm_hash=title_hash("A Great Paper"),
    )
    db.add(paper)
    db.commit()

    candidate = PaperCandidate(
        title="Another Title",
        abstract="",
        authors=["Alice"],
        year=2024,
        source="arxiv",
        source_id="2401.00001",
        doi="10.1000/xyz",
        url="https://arxiv.org/abs/2401.00001",
    )

    assert find_existing_paper(db, candidate).id == paper.id


def test_find_existing_paper_by_fuzzy_title_and_author():
    db = build_test_session()
    paper = Paper(
        title="Efficient Test Time Scaling for Language Models",
        abstract="",
        authors="Alice Smith, Bob Lee",
        year=2024,
        source="openalex",
        source_id="W999",
        doi=None,
        url="https://example.com/tts",
        title_norm_hash=title_hash("Efficient Test Time Scaling for Language Models"),
    )
    db.add(paper)
    db.commit()

    candidate = PaperCandidate(
        title="Efficient Test-Time Scaling for Language Models",
        abstract="",
        authors=["Alice Smith", "Carol"],
        year=2024,
        source="arxiv",
        source_id="2401.99999",
        doi=None,
        url="https://arxiv.org/abs/2401.99999",
    )

    assert find_existing_paper(db, candidate).id == paper.id
