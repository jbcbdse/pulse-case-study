from signalboard.util.users import format_user


def test_format_user_with_prefix():
    assert format_user("user_abc123") == "MrSmithabc123"


def test_format_user_without_prefix():
    assert format_user("abc123") == "MrSmithabc123"
