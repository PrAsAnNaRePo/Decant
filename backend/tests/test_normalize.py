from app.traces.normalize import normalize_input, normalize_response


def test_chat_completions():
    messages = [
        {"role": "developer", "content": "Be brief."},
        {"role": "user", "content": [{"type": "text", "text": "What is this?"},
                                     {"type": "image_url", "image_url": {"url": "data:..."}}]},
        {"role": "assistant", "content": None,
         "tool_calls": [{"id": "1", "type": "function",
                         "function": {"name": "lookup", "arguments": "{\"id\": 42}"}}]},
        {"role": "tool", "tool_call_id": "1", "content": "found"},
    ]
    assert normalize_input("chat.completions", {"model": "m"}, messages) == [
        {"role": "system", "content": "Be brief."},
        {"role": "user", "content": "What is this?\n[image]"},
        {"role": "assistant", "content": '[tool call] lookup({"id": 42})'},
        {"role": "tool", "content": "found"},
    ]
    assert normalize_response("chat.completions", {"role": "assistant", "content": "A cat.", "refusal": None}) == [
        {"role": "assistant", "content": "A cat."}
    ]


def test_responses_string_input_instructions_and_reasoning_dropped():
    assert normalize_input("responses", {"instructions": "Be brief."}, ["hi"]) == [
        {"role": "system", "content": "Be brief."},
        {"role": "user", "content": "hi"},
    ]
    output = [
        {"type": "reasoning", "summary": []},
        {"type": "function_call", "name": "lookup", "arguments": "{}"},
        {"type": "message", "role": "assistant",
         "content": [{"type": "output_text", "text": "Done."}]},
    ]
    assert normalize_response("responses", output) == [
        {"role": "assistant", "content": "[tool call] lookup({})"},
        {"role": "assistant", "content": "Done."},
    ]


def test_anthropic_system_tools_and_thinking():
    config = {"system": [{"type": "text", "text": "You are Acme support."}]}
    messages = [
        {"role": "user", "content": "Where is order 42?"},
        {"role": "assistant", "content": [{"type": "thinking", "thinking": "hmm"},
                                          {"type": "tool_use", "id": "t", "name": "lookup", "input": {"id": 42}}]},
        {"role": "user", "content": [{"type": "tool_result", "tool_use_id": "t", "content": "shipped"},
                                     {"type": "text", "text": "thanks"}]},
    ]
    assert normalize_input("messages", config, messages) == [
        {"role": "system", "content": "You are Acme support."},
        {"role": "user", "content": "Where is order 42?"},
        {"role": "assistant", "content": '[tool call] lookup({"id": 42})'},
        {"role": "tool", "content": "shipped"},
        {"role": "user", "content": "thanks"},
    ]
    assert normalize_response("messages", {"role": "assistant", "content": [{"type": "text", "text": "It shipped."}]}) == [
        {"role": "assistant", "content": "It shipped."}
    ]


def test_garbage_is_skipped_not_raised():
    messages = [None, 5, {"role": ["x"], "content": {"type": ["y"]}}, {"role": "user", "content": [1, None]}]
    assert normalize_input("chat.completions", "not a dict", messages) == []
    assert normalize_response("responses", "oops") == [{"role": "user", "content": "oops"}]
