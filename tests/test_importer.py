"""Text written somewhere else, put into the Studio's format: what is recognised, what is kept word for word, and the page around it."""
import json, re

import pytest

from html2mp4 import ai, importer, script
from test_chat_ui import app, bare, new_module   # noqa: F401

FOREIGN = ("**Video Script: Your First Week**\n\nSLIDE 1 - Welcome (0:00-0:20)\nVISUAL: Drone shot of the office\nNARRATOR: \"Welcome to Acme! We're thrilled you're here.\"\n\n"
           "SLIDE 2 - Getting set up (0:20-0:50)\nMUSIC: upbeat and light\nNARRATOR: On Monday, pick up your laptop from the desk on floor three. Then sign in.\n")
GOOD = ("Title: Your First Week\n\n## Welcome\nNote: Drone shot of the office\nSay: Welcome to Acme!\nSay: We're thrilled you're here.\n\n## Getting set up\n"
        "Note: upbeat and light music\nSay: On Monday, pick up your laptop from the desk on floor three.\nSay: Then sign in.\n")


class U: input_tokens, output_tokens = 1000, 500


def seen_news(pg):
    pg.wait_for_timeout(1200); pg.evaluate("$('#wnDlg') && $('#wnDlg').open && $('#wnDlg').close()")      # the release notes open by themselves once


def claude(*answers, seen=None):
    left = list(answers)
    def call(system, content, schema, effort="low", max_tokens=0, on_text=None, on_thinking=None, messages=None):
        if seen is not None: seen.append((system, messages))
        return {"script": left.pop(0) if len(left) > 1 else left[0], "notes": []}, U()
    return call


def test_what_already_fits_and_what_does_not():
    assert importer.look(GOOD)["fits"] and importer.look("Title: New module\n")["kind"] == "empty" and importer.look("")["fits"]
    assert importer.look(FOREIGN) == {"fits": False, "kind": "script", "free": False, "words": importer.look(FOREIGN)["words"]}
    assert importer.look("offsite notes\n- flights over 6h premium ok\n- hotel cap 220\nstarts in February")["kind"] == "notes"
    scenes = "My talk\n\nScene 1: Open\nMusic: upbeat and light\nHello and welcome.\n"
    assert script.parse(scenes) and not importer.look(scenes)["fits"]                           # it parses, but "Music: upbeat" would be read aloud
    assert not importer.look("Title: x\n\n## A\nSay: Hi there my friend.\nMusic: upbeat\n")["fits"]
    assert importer.look("My talk\n\nScene 1: Open\nHere's the thing: you can start today.\n")["fits"]


def test_an_ais_wrapping_is_removed_without_ai():
    t = "Title: working name\nSure! Here you go:\n\n```\nTitle: Coffee\n\n### Why coffee\n**Say:** Coffee wakes you up.\n• Morning\n---\n```\nWant changes?"
    def never(*a, **k): raise AssertionError("no AI needed")
    r = importer.convert(t, call=never)
    assert r["script"] == "Title: Coffee\n\n## Why coffee\nSay: Coffee wakes you up.\n- Morning\n" and r["cost"] == 0 and not r["ai"] and not r["missing"]


def test_formatting_is_checked_word_for_word_and_corrected_once():
    r = importer.convert(FOREIGN, call=claude(GOOD))
    assert r["changed"] == r["missing"] == [] and (r["slides"], r["lines"]) == (2, 4)
    seen = []
    r = importer.convert(FOREIGN, call=claude(GOOD.replace("thrilled", "delighted"), GOOD, seen=seen))
    assert r["changed"] == [] and len(seen) == 2 and "delighted" in seen[1][1][-1]["content"]
    r = importer.convert(FOREIGN, call=claude(GOOD.replace("Say: Then sign in.\n", "Say: Then sign in.\nSay: Welcome to Acme!\n")))
    assert r["changed"] == ["Welcome to Acme!"]                                                 # repeated: told, not hidden
    r = importer.convert(FOREIGN, call=claude(GOOD.replace("Say: On Monday, pick up your laptop from the desk on floor three.\n", "")))
    assert r["missing"] == ["On Monday, pick up your laptop from the desk on floor three."]
    with pytest.raises(ai.AIError, match="hasn't been changed"): importer.convert(FOREIGN, call=claude("nonsense"))


def test_writing_from_notes_uses_the_tone_and_is_not_compared():
    seen = []; r = importer.convert("hotel cap 220\nflights", "write", "witty", call=claude(GOOD, seen=seen))
    assert r["changed"] == [] and "Witty" in seen[0][0] and "never invent" in seen[0][0]


def test_the_guide_for_other_ais_is_right():
    g = importer.ai_guide(); examples = re.findall(r"```\n(Title.*?)```", g, re.S)
    assert examples and all(script.parse(e) for e in examples)
    for line in re.findall(r"`(Say|Show|Note|Map|Hold|Title|Subtitle):", g): assert script.MARKER.match(f"{line}: x")
    for mark in ("pause", "pause 2s", "slow", "excited", "warm", "curious", "serious"): assert f"[{mark}]" in g and script._marker(mark)


def test_the_page_offers_to_format_and_undo(bare, app, monkeypatch):
    monkeypatch.setattr(ai, "structured", claude(GOOD))
    new_module(bare, "Pasted"); pg = bare
    seen_news(pg)
    pg.wait_for_selector("#wFmt.start"); assert pg.locator("#wFmt .chip").count() == 4
    pasted = "Title: Pasted\n" + FOREIGN + "\nSLIDE 3 - Meet people\nNARRATOR: Your buddy will find you at lunch.\n"
    pg.fill("#wScript", pasted); pg.wait_for_selector("#wFmt.offer")
    assert "isn't in the Studio's format" in pg.inner_text("#wFmt") and pg.input_value("#wScript") == pasted     # nothing happens by itself
    pg.click("#wFmt [data-f=format]"); pg.wait_for_selector("#wFmt.done")
    assert pg.input_value("#wScript") == GOOD and "buddy will find you" in pg.inner_text("#wFmt") and "to check" in pg.inner_text("#wFmt")
    assert not pg.evaluate("box.readOnly"); pg.wait_for_function("$('#wStatus').classList.contains('ok')")
    pg.click("#wFmt [data-f=undo]"); assert pg.input_value("#wScript") == pasted
    pg.wait_for_selector("#wFmt.offer"); pg.click("#wFmt [data-f=hush]"); pg.wait_for_timeout(1500); assert pg.is_hidden("#wFmt")
    pg.click("#wHelp"); assert pg.is_visible("#wGuideCopy")


def test_an_empty_script_has_outlines_and_tab_writes_the_next_line(bare, app):
    new_module(bare, "Fresh"); pg = bare; seen_news(pg)
    pg.click("#wFmt [data-o='How-to']"); t = pg.input_value("#wScript")
    assert t.startswith("Title: Fresh") and t.count("\n## ") == 6 and pg.is_hidden("#wFmt") and "err" not in pg.get_attribute("#wStatus", "class")
    pg.evaluate("box.value = 'Title: Fresh\\n'; box.focus(); box.setSelectionRange(13, 13)")
    for key, typed in (("Say: ", "Hi there."), ("## ", "One"), ("Show: ", "A · B"), ("Note: ", "two cards"), ("Say: ", "A and B.")):
        pg.wait_for_function("k => document.querySelector('.ghost-line') && document.querySelector('.ghost-line').textContent.startsWith(k)", arg=key)
        pg.keyboard.press("Tab"); pg.keyboard.type(typed); pg.keyboard.press("Escape"); pg.keyboard.press("Enter")
        if key == "Say: " and typed.startswith("Hi"): pg.keyboard.press("Enter")
    m = script.parse(pg.input_value("#wScript")); assert (m.intro, m.slides[0].title, m.slides[0].show, m.slides[0].say) == (["Hi there."], "One", ["A", "B"], ["A and B."])


def test_toolbar_error_retry(bare, app, monkeypatch):
    pg = bare; new_module(pg, "Errors"); seen_news(pg); pg.click("#wFormat"); assert "Paste a script" in pg.inner_text("#toast")
    def boom(*a, **k): raise ai.AIError("Anthropic's rate limit was reached. Wait a minute and try again.")
    monkeypatch.setattr(ai, "structured", boom); pg.fill("#wScript", FOREIGN); pg.click("#wFmt [data-f=format]"); pg.wait_for_selector("#wFmt.failed")
    assert "rate limit" in pg.inner_text("#wFmt") and pg.input_value("#wScript") == FOREIGN and not pg.evaluate("box.readOnly")
    monkeypatch.setattr(ai, "structured", claude(GOOD)); pg.click("#wFmt [data-f=format]"); pg.wait_for_selector("#wFmt.done"); assert pg.input_value("#wScript") == GOOD
    pg.click("#wFormat"); pg.wait_for_selector("#wFmt.offer"); assert "again" in pg.inner_text("#wFmt")


def test_leaving_the_module_while_it_is_formatted(bare, app, monkeypatch):
    """The other module stays as it is, and the result waits in the module it belongs to."""
    import time
    def slow(*a, **k): time.sleep(3); return claude(GOOD)(*a, **k)
    monkeypatch.setattr(ai, "structured", slow); pg = bare; new_module(pg, "First"); seen_news(pg); first = pg.evaluate("W.project")
    pg.fill("#wScript", FOREIGN); pg.click("#wFmt [data-f=format]"); pg.wait_for_selector("#wFmt.working")
    new_module(pg, "Second"); pg.wait_for_selector("#wFmt.start", timeout=2500)
    assert not pg.evaluate("box.readOnly || box.classList.contains('ai-busy')")
    pg.evaluate("id => openProject(id)", first); pg.wait_for_selector("#wFmt.working"); assert pg.evaluate("box.readOnly")                 # back again: still going
    pg.evaluate("openProject('Second')"); pg.wait_for_function("$('#toast').textContent.includes('is ready')", timeout=9000)
    assert pg.input_value("#wScript") == "Title: Second\n"
    pg.evaluate("id => openProject(id)", first); pg.wait_for_selector("#wFmt.done"); assert pg.input_value("#wScript") == GOOD and not pg.evaluate("box.readOnly")
    pg.click("#wFmt [data-f=undo]"); assert pg.input_value("#wScript") == FOREIGN


def test_free_paste_key_events_and_file(bare, app, monkeypatch, tmp_path):
    def never(*a, **k): raise ai.AIError("should not be called")
    monkeypatch.setattr(ai, "structured", never); pg = bare; pg.context.grant_permissions(["clipboard-read", "clipboard-write"]); new_module(pg, "Paste"); seen_news(pg)
    fenced = "Sure! Here you go:\n\n```\nTitle: Coffee\n\n## Why coffee\n**Say:** Coffee wakes you up.\n```\n"
    pg.evaluate("t => navigator.clipboard.writeText(t)", fenced); pg.click("#wEditor .cm-content"); pg.keyboard.press("Meta+a"); pg.keyboard.press("Meta+v")
    pg.wait_for_selector("#wFmt.offer"); assert "free" in pg.inner_text("#wFmt"); pg.click("#wFmt [data-f=format]"); pg.wait_for_selector("#wFmt.done"); assert pg.input_value("#wScript") == "Title: Coffee\n\n## Why coffee\nSay: Coffee wakes you up.\n"
    f = tmp_path / "s.txt"; f.write_text(FOREIGN + "\nNARRATOR: One more line here so it is long enough to count.\n"); pg.set_input_files("#wFile", str(f)); pg.wait_for_selector("#wFmt.offer")
    pg.click("#wHelp"); pg.click("#wGuideCopy"); pg.wait_for_function("$('#toast').textContent.startsWith('Copied')"); assert pg.evaluate("navigator.clipboard.readText()") == importer.ai_guide()
    with pg.expect_download() as d: pg.click("a[href*='ai-guide']")
    assert d.value.suggested_filename == "narrated-slides-script-guide.md"


def test_outlines_and_slides(bare, app):
    pg = bare; new_module(pg, "Outlines"); seen_news(pg)
    for k in ("Explain something", "How-to", "Introduce a product", "Announce a change"):
        pg.evaluate("box.value = 'Title: Outlines\\n'"); pg.wait_for_selector("#wFmt.start"); pg.click(f"[data-o='{k}']"); assert pg.input_value("#wScript").count("\n## ") >= 5
    for i, name in enumerate(("a few points", "steps", "this versus that", "one big number", "a map route", "next step")):
        pg.evaluate("box.value = 'Title: T\\n\\n'; box.focus(); box.setSelectionRange(10, 10)"); pg.keyboard.type("slide"); pg.wait_for_selector(".cm-tooltip-autocomplete"); pg.click(f".cm-tooltip-autocomplete li:has-text('{name}')")
        pg.keyboard.type("Hello there."); m = script.parse(pg.input_value("#wScript")); assert m.slides[0].say == ["Hello there."], name
    pg.evaluate("box.value = 'Title: T\\n\\n## A\\nSay: One.\\n'; box.focus()"); pg.evaluate("box.setSelectionRange(4, 4)"); pg.wait_for_timeout(200); assert pg.locator(".ghost-line").count() == 0
