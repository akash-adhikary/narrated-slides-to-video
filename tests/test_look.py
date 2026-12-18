"""What the assistant can see and check: pictures of a slide at a moment, the timeline, trying an edit, and judging a finished change."""
import io, json, types
import pytest
from PIL import Image
from html2mp4 import ai, chat, compose, config, look, projects, script, studio

S = """Title: T

## Charts
Show: Old way · New way
Say: Here is the old way.
Hide: Old way
Show now: New way
Say: And here is the new one.
"""


@pytest.fixture
def helper():
    h = look.Helper(S, compose.basic_module(script.parse(S), config.brand(), script_text=S), S); yield h; h.close()


def test_a_slide_is_seen_at_the_moment_asked_for(helper):
    blocks, bad = helper.run("look_at_slide", {"slide": "s1", "step": 0})
    assert not bad and "step 0" in blocks[0]["text"] and blocks[1]["source"]["media_type"] == "image/jpeg"
    assert "“Old way”" in blocks[2]["text"].replace("01 ", "") or "Old way" in blocks[2]["text"]; assert "not on screen" in blocks[2]["text"]         # the new way isn't there yet
    a, b = helper.eyes.picture("s1", 0)[0], helper.eyes.picture("s1", 1)[0]
    assert Image.open(io.BytesIO(a)).size == (1280, 720) and a != b and helper.eyes.picture("s1")[1:] in [(0, 0), (1, 2)]
    assert helper.run("look_at_slide", {"slide": "s9", "step": None})[1] and [u["tool"] for u in helper.used] == ["look_at_slide"] * 2


def test_timing_is_listed_in_order_and_an_edit_can_be_tried_without_making_it(helper):
    t, bad = helper.run("check_timing", {"slides": [], "edits": None}); order = [t.index(x) for x in ("slide s1 appears", "old way.", "HIDE", "SHOW", "new one.")]
    assert not bad and order == sorted(order)
    tried, bad = helper.run("check_timing", {"slides": ["s1"], "edits": [{"op": "replace", "slide": "s1", "text": "## Charts\nSay: One.\n\n[pause 3s]\nSay: Two."}]})
    at = lambda who: float(next(l for l in tried.splitlines() if who in l).split()[0]); assert not bad and at("Two.") - at("One.") > 3 and helper.script == S
    assert helper.run("check_timing", {"slides": [], "edits": [{"op": "delete", "slide": "s7", "text": ""}]})[1]               # what is wrong is said, not raised
    for _ in range(look.LIMIT): helper.run("check_timing", {"slides": [], "edits": None})
    assert "enough looking" in helper.run("check_timing", {"slides": [], "edits": None})[0]


def test_the_assistant_looks_before_it_answers(monkeypatch):
    sent = []
    def request(system, messages, schema, effort, max_tokens, on_text=None, on_thinking=None, extra=None):
        sent.append((json.loads(json.dumps(messages, default=str)), extra)); use = types.SimpleNamespace(input_tokens=10, output_tokens=5)
        if len(sent) == 1: return types.SimpleNamespace(usage=use, content=[types.SimpleNamespace(type="tool_use", id="t1", name="check_timing", input={"slides": [], "edits": None})])
        return types.SimpleNamespace(usage=use, content=[types.SimpleNamespace(type="text", text='{"a": 1}')])
    monkeypatch.setattr(ai, "_request", request); asked = []
    got, usage = ai.structured("s", "hi", {}, tools=look.TOOLS, run_tool=lambda n, a: (asked.append(n) or "ok", False))
    assert got == {"a": 1} and asked == ["check_timing"] and usage.input_tokens == 20
    assert sent[1][0][-1]["content"][0] == {"type": "tool_result", "tool_use_id": "t1", "content": "ok"} and sent[0][0][0]["content"][0]["cache_control"]


def test_what_is_in_front_of_the_person_goes_with_the_message(helper):
    seen = {}
    def call(system, content, schema, **k): seen.update(k); return {"reply": "ok", "script": None, "edits": [], "summary": [], "visual_requests": [], "suggestions": [], "image_ops": []}, types.SimpleNamespace(input_tokens=1, output_tokens=1)
    chat.turn([{"role": "user", "content": "this is too small"}], S, True, {}, call=call, helper=helper, viewing={"slide": "s1", "step": 1})
    blocks = seen["messages"][-1]["content"]
    assert "in front of them" in blocks[0]["text"] and any(b["type"] == "image" for b in blocks) and [t["name"] for t in seen["tools"]][:2] == ["look_at_slide", "check_timing"] and "web_search" in [t["name"] for t in seen["tools"]]


def test_a_change_that_is_not_there_yet_gets_one_more_go(tmp_path, monkeypatch):
    monkeypatch.setattr(projects, "MODULES", tmp_path); p = projects.create("T", S); page = compose.basic_module(script.parse(S), config.brand(), script_text=S)
    projects.save_version(p["id"], page, {"s1": {}}, "first"); p = projects.get(p["id"]); m = script.parse(S)
    answers = [{"done": False, "seen": "Still small.", "fix": "Make it 900 wide."}, {"done": True, "seen": "Bigger now.", "fix": ""}]; asked = []
    monkeypatch.setattr(look, "check_change", lambda *a, **k: (answers.pop(0), 0.01)); monkeypatch.setattr(studio.design, "design", lambda *a, **k: asked.append(k["feedback"]) or {"html": page, "slides": {}, "issues": [], "cost": 0.1})
    job = {"activity": []}; res = studio.checked_design(job, p, m, {}, None, {"html": page, "slides": {}, "issues": [], "cost": 0.2}, ["s1"], "make it bigger", None, lambda *a: None, lambda *a: job["activity"].append(a), None)
    assert job["checked"] == {"done": True, "seen": "Bigger now."} and "Make it 900 wide." in asked[0] and abs(res["cost"] - 0.32) < 1e-9
