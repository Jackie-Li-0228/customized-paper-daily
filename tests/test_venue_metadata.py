from app.services.venue_metadata import infer_ccf_from_venue_name, infer_presentation_type


def test_infer_ccf_from_venue_name_matches_common_ai_venue():
    rank, category = infer_ccf_from_venue_name("Conference on Computer Vision and Pattern Recognition")
    assert rank == "A"
    assert category == "Computer Vision"


def test_infer_ccf_from_venue_name_matches_robotics_journal():
    rank, category = infer_ccf_from_venue_name("IEEE Robotics and Automation Letters")
    assert rank == "B"
    assert category == "Robotics"


def test_infer_presentation_type_from_text():
    assert infer_presentation_type("Accepted as Spotlight presentation at ICLR 2025") == "spotlight"
    assert infer_presentation_type("Poster presentation") == "poster"
