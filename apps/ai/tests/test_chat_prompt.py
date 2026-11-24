import re

import pytest

from app.chat.prompt import build_chat_messages


def test_user_message_numbers_chunks_in_input_order_and_includes_question():
    question = "What should I do before service?"
    chunks = [
        {"title": "Storage", "content": "Label the containers.", "source_url": "https://example.org/storage"},
        {"title": "Cleaning", "content": "Wash the counters.", "source_url": "https://example.org/cleaning"},
    ]

    messages = build_chat_messages(question, chunks)

    assert [message["role"] for message in messages] == ["system", "user"]
    content = messages[1]["content"]
    first = content.index("[1] Storage\nLabel the containers.")
    second = content.index("[2] Cleaning\nWash the counters.")
    assert first < second < content.index(question)
    for message in messages:
        for chunk in chunks:
            assert chunk["source_url"] not in message["content"]


def test_each_call_wraps_the_excerpts_in_a_different_marker():
    chunks = [{"title": "Storage", "content": "Label the containers."}]
    pattern = r"<([^<>\s]+)>\n\[1\] Storage\nLabel the containers\.\n</\1>"
    markers = []
    for _ in range(2):
        _, user = build_chat_messages("How should I store food?", chunks)
        match = re.search(pattern, user["content"])
        assert match is not None
        markers.append(match.group(1))

    assert markers[0] != markers[1]


def test_empty_chunks_raise_value_error():
    with pytest.raises(ValueError):
        build_chat_messages("How should I store food?", [])
