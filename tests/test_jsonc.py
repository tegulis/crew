import json

import pytest

from crew import jsonc


def test_comments_and_trailing_commas_are_dropped():
    text = """{
      // a line comment
      "a": [1, 2, /* inline */ 3,],
      "b": { "c": true, }, /* a block
      comment */
    }"""
    assert jsonc.loads(text) == {"a": [1, 2, 3], "b": {"c": True}}


def test_a_trailing_comma_before_a_comment_is_dropped():
    assert jsonc.loads('{"a": 1, // last\n}') == {"a": 1}


def test_strings_keep_what_looks_like_a_comment_or_a_trailing_comma():
    text = '{"url": "https://opencode.ai/config.json", "glob": "/* not a comment */", "tail": ",]", "q": "\\"//"}'
    assert jsonc.loads(text) == {
        "url": "https://opencode.ai/config.json",
        "glob": "/* not a comment */",
        "tail": ",]",
        "q": '"//',
    }


def test_broken_json_is_reported():
    with pytest.raises(json.JSONDecodeError):
        jsonc.loads('{"a": }')
