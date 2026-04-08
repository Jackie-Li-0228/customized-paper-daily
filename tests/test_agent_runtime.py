from app.agents.runtime import (
    ACTION_ADD_TOPIC,
    ACTION_GET_PROFILE,
    ACTION_HELP,
    ACTION_LIST_RECOMMENDATIONS,
    ACTION_REFRESH_AND_LIST,
    _parse_slash_command,
)


def test_non_slash_message_does_not_trigger_command_mode():
    assert _parse_slash_command("分析一下推荐的这些论文") is None


def test_profile_slash_command():
    intent = _parse_slash_command("/profile")
    assert intent is not None
    assert intent.action == ACTION_GET_PROFILE


def test_refresh_slash_command_with_limit():
    intent = _parse_slash_command("/refresh 8")
    assert intent is not None
    assert intent.action == ACTION_REFRESH_AND_LIST
    assert intent.limit_per_provider == 8


def test_list_slash_command():
    intent = _parse_slash_command("/list")
    assert intent is not None
    assert intent.action == ACTION_LIST_RECOMMENDATIONS


def test_add_topic_slash_command():
    intent = _parse_slash_command('/add-topic side "inference efficiency"')
    assert intent is not None
    assert intent.action == ACTION_ADD_TOPIC
    assert intent.kind == "side"
    assert intent.topic == "inference efficiency"


def test_unknown_slash_command_maps_to_help():
    intent = _parse_slash_command("/unknown")
    assert intent is not None
    assert intent.action == ACTION_HELP
