import re

_USER_SUFFIX = re.compile(r"^user_(.+)$")


def format_user(user_id: str) -> str:
    """Format user_abc123 as MrSmithabc123."""
    match = _USER_SUFFIX.match(user_id)
    suffix = match.group(1) if match else user_id
    return f"MrSmith{suffix}"
