"""docmem librarian: the model decides, the code guards. Fake models stand in for Claude; no network."""

import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

pytest.importorskip("nanolance")

from docmem import librarian
from test_surf import _run
from test_sysmap import rig  # noqa: F401  (fixture)


class Scripted:
    """Plays back turns of the text protocol and keeps what it was sent."""

    def __init__(self, *replies):
        self.replies, self.sent = list(replies), []

    def complete(self, system, user, max_tokens=None, reasoning_effort=None):
        self.sent.append(user)
        return self.replies.pop(0)


def call(*calls):
    return json.dumps({"notes": "n", "calls": [{"tool": t, "args": a} for t, a in calls]})


def ask(rig, *replies, **kw):  # noqa: F811
    chat = Scripted(*replies)
    return chat, _run(librarian.answer(rig[2], librarian.Text(chat), "What is the rating of the camera cable?", **kw))


def test_lookups_of_one_turn_run_together_and_the_conversation_only_grows(rig):  # noqa: F811
    chat, res = ask(rig, call(("map", {"components": ["Camera cable"]}), ("find", {"queries": ["camera cable rating"]})),
                    call(("read", {"targets": ["H1"]})), "ANSWER: The rating is 4.5 A (`H1`).")
    assert res["answer"] == "The rating is 4.5 A (`H1`)." and not res["unread"] and not res["stopped"]
    assert [c["tool"] for c in res["calls"]] == ["map", "find", "read"] and res["turns"] == 3
    assert "The system map:" in chat.sent[0]
    for a, b in zip(chat.sent, chat.sent[1:]):
        assert b.startswith(a.rsplit("### ", 1)[0])


def test_an_answer_with_unread_numbers_goes_back_once(rig):  # noqa: F811
    chat, res = ask(rig, "ANSWER: The rating is 77.25 A.", "ANSWER: The rating is 88.25 A.")
    assert "77.25" in chat.sent[1].split("have a number that no lookup returned")[1]
    assert res["answer"].endswith("88.25 A.") and len(res["unread"]) == 1
    assert "Check these lines" in librarian.render(res)
    _, res = ask(rig, "ANSWER: The rating is 77.25 A.", check=False)
    assert res["turns"] == 1
    _, res = ask(rig, "ANSWER: The rating is 77.25 A.", "KEEP")
    assert res["answer"].endswith("77.25 A.") and len(res["unread"]) == 1


def test_wrong_and_repeated_calls_are_explained_not_raised(rig):  # noqa: F811
    find = ("find", {"queries": ["camera cable"]})
    chat, res = ask(rig, call(("read", {}), ("grep", {"x": 1}), ("map", {"list": "all"}), ("read", {"targets": ["H99"]}), find, find),
                    '{"calls": [{"tool": "find", "queries": ["harness"]}]}', '{"calls": [{"tool": ', "ANSWER: x")
    assert "read needs `targets`" in chat.sent[1] and "no tool 'grep'" in chat.sent[1] and "must be one of" in chat.sent[1]
    assert "You already ran this lookup" in chat.sent[1]
    assert res["calls"][-1] == {"tool": "find", "args": {"queries": ["harness"]}}  # arguments beside the tool name are accepted
    assert "could not be used" in chat.sent[3] and res["answer"] == "x"


def test_the_turn_limit_ends_in_an_answer(rig):  # noqa: F811
    turns = [call(("find", {"queries": [f"word{i}"]})) for i in range(2)]
    chat, res = ask(rig, *turns, "ANSWER: partial", max_turns=2)
    assert res["answer"] == "partial" and "No more lookups" in chat.sent[-1]


def test_numbers_of_citations_and_lists_are_not_facts():
    seen = "mass 1.5 kg"
    assert librarian.unread("1. mass 1.5 kg (`unit_b/cards.csv:12-14`, :7, H31)", seen) == []
    assert len(librarian.unread("mass 1.6 kg", seen)) == 1


@pytest.fixture
def api():
    """A stand-in for the Messages API: plays back responses, keeps the requests."""
    state = {"bodies": [], "replies": []}

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            state["bodies"].append(json.loads(self.rfile.read(int(self.headers["content-length"]))))
            content, stop = state["replies"].pop(0)
            if stop == 401:
                self.send_response(401)
                self.end_headers()
                return
            out = json.dumps({"id": "m", "type": "message", "role": "assistant", "model": "claude-haiku-5-5", "content": content,
                              "stop_reason": stop, "stop_sequence": None,
                              "usage": {"input_tokens": 10, "output_tokens": 5, "cache_read_input_tokens": 7}}).encode()
            self.send_response(200)
            self.send_header("content-type", "application/json")
            self.send_header("content-length", str(len(out)))
            self.end_headers()
            self.wfile.write(out)

        def log_message(self, *a):
            pass

    server = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    import anthropic

    state["client"] = anthropic.Anthropic(api_key="test", base_url=f"http://127.0.0.1:{server.server_port}", max_retries=0)
    yield state
    server.shutdown()


def test_claude_keeps_its_thinking_and_the_prefix(rig, api):  # noqa: F811
    think = {"type": "thinking", "thinking": "", "signature": "sig"}
    use = lambda i, name, args: {"type": "tool_use", "id": i, "name": name, "input": args}  # noqa: E731
    api["replies"] = [
        ([think, use("a", "find", {"queries": ["camera cable rating"]}), use("b", "read", {})], "tool_use"),
        ([think, use("c", "read", {"targets": ["H1"]})], "max_tokens"),
        ([think, {"type": "text", "text": "The rating is 77.25 A."}], "end_turn"),
        ([{"type": "text", "text": "KEEP"}], "end_turn")]
    model = librarian.Claude("claude-haiku-5-5", "high", client=api["client"])
    res = _run(librarian.answer(rig[2], model, "What is the rating of the camera cable?"))
    first, second, third, fourth = api["bodies"]
    assert res["answer"] == "The rating is 77.25 A." and res["usage"]["cache_read_input_tokens"] == 28
    assert first["output_config"] == {"effort": "high"} and first["cache_control"] == {"type": "ephemeral"}
    assert not {"temperature", "top_p", "top_k", "thinking"} & set(first)
    for a, b in zip(api["bodies"], api["bodies"][1:]):  # append-only, the same tools and rules: cache and reasoning hold
        assert b["messages"][:len(a["messages"])] == a["messages"] and (a["tools"], a["system"]) == (b["tools"], b["system"])
    assert second["messages"][1]["content"][0] == think
    assert [(x["tool_use_id"], x["is_error"]) for x in second["messages"][2]["content"]] == [("a", False), ("b", True)]
    cut = third["messages"][-1]["content"]
    assert cut[0]["is_error"] and "not run" in cut[0]["content"] and [c["tool"] for c in res["calls"]] == ["find", "read"]
    assert "77.25" in fourth["messages"][-1]["content"]


def test_a_refusal_is_reported(rig, api):  # noqa: F811
    api["replies"] = [([], "refusal")]
    res = _run(librarian.answer(rig[2], librarian.Claude("claude-haiku-5-5", client=api["client"]), "x"))
    assert not res["answer"] and "declined" in librarian.render(res)


def test_a_rejected_key_gives_a_message(rig, api):  # noqa: F811
    api["replies"] = [([], 401)]
    with pytest.raises(SystemExit, match="refused the key"):
        _run(librarian.answer(rig[2], librarian.Claude("claude-haiku-5-5", client=api["client"]), "x"))


def test_ask_prints_the_models_answer(rig, monkeypatch, capsys, tmp_path):  # noqa: F811
    """`docmem ask` once crashed after every model answer, with learning on (the default)."""
    from docmem import ask as one_shot

    reply = tmp_path / "reply.sh"
    reply.write_text("cat > /dev/null; echo 'The rating is 4.5 A [1].'\n")
    monkeypatch.delenv("DOCMEM_API_BASE", raising=False)
    monkeypatch.setenv("DOCMEM_LLM_CMD", f"sh {reply}")
    monkeypatch.setattr(one_shot.store, "configure", lambda *a, **k: None)  # the rig's store, with its test embedder
    one_shot.main(["--db", str(rig[2].root), "What is the rating of the camera cable?"])
    assert "The rating is 4.5 A [1]." in capsys.readouterr().out


def test_claude_over_the_openai_route_is_warned_about(rig, monkeypatch, capsys):  # noqa: F811
    """DOCMEM_API_BASE is often set for a local model, and then catches Haiku too."""
    from docmem import librarian, llm

    class Chat:
        def complete(self, *a, **k):
            return "ANSWER:\nNot documented."

    monkeypatch.setattr(librarian.store, "configure", lambda *a, **k: None)  # the rig's store, with its test embedder
    monkeypatch.setattr(llm, "open_chat", lambda *a, **k: Chat())
    monkeypatch.setenv("DOCMEM_API_BASE", "http://127.0.0.1:1/v1")
    for model, warned in (("claude-haiku-5-5", True), ("some-local-model", False)):
        librarian.main(["--db", str(rig[2].root), "--model", model, "--quiet", "What is the rating of the camera cable?"])
        out = capsys.readouterr()
        assert "Not documented" in out.out and ("use the Anthropic API" in out.err) is warned
