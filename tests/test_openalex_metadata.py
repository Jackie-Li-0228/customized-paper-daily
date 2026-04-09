from app.services.venue_metadata import _parse_openalex_work


def test_openalex_repository_source_is_not_treated_as_venue():
    item = {
        "publication_date": "2026-04-02",
        "primary_location": {
            "source": {
                "display_name": "arXiv (Cornell University)",
                "type": "repository",
                "host_organization_name": "Cornell University",
            }
        },
    }
    metadata = _parse_openalex_work(item)
    assert metadata.venue_name == ""
    assert metadata.venue_type == "repository"
    assert metadata.publisher == ""
    assert metadata.ccf_rank == ""
