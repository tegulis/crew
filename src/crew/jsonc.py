"""Reads JSON with comments and trailing commas, the format of OpenCode's configuration files."""

import json
import re
from typing import Any

_STRING = r'"(?:\\.|[^"\\])*"'
_COMMENT = re.compile(_STRING + r"|//[^\n]*|/\*.*?\*/", re.DOTALL)
_TRAILING_COMMA = re.compile(_STRING + r"|,(?=\s*[}\]])")


def _keep_strings(match: re.Match[str]) -> str:
    """Drops the match unless it is a string literal: `//` inside a URL is not a comment."""
    text = match.group(0)
    return text if text.startswith('"') else ""


def loads(text: str) -> Any:
    """Parses JSONC. Raises `json.JSONDecodeError` when the text is not JSON after comments and trailing commas go."""
    without_comments = _COMMENT.sub(_keep_strings, text)
    return json.loads(_TRAILING_COMMA.sub(_keep_strings, without_comments))
