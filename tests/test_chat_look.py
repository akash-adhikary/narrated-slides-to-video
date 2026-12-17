"""How the script assistant's conversation looks: what it writes is formatted, long messages fold, and a changed slide leads to the script."""
from test_chat_ui import app, bare, page, DRAFT   # noqa: F401


def md(page, text): return page.evaluate("t => md(t)", text)


def test_replies_are_formatted_and_nothing_in_them_becomes_markup(page):
    assert md(page, "### Check\n1. One\n2. Two:\n   - a\n   - b\n\nThen **bold**, *soft* and `code`.") == (
        '<h6>Check</h6><ol start="1"><li>One</li><li>Two:<ul><li>a</li><li>b</li></ul></li></ol><p>Then <b>bold</b>, <em>soft</em> and <code>code</code>.</p>')
    assert md(page, "> She said so.\n> Twice.") == "<blockquote>She said so.<br>Twice.</blockquote>"
    assert md(page, "```\njust text\n```") == "<pre>just text</pre>" and md(page, "Note: this is prose.") == "<p>Note: this is prose.</p>"
    s = md(page, "```\n## A slide\nShow: One\nSay: [warm] Hi.\nSpotter say: Woof")                          # still being written: no closing fence yet
    assert all(x in s for x in ('class="slide"', 'class="seen"', 'class="heard"', 'class="char"', '<span class="t">[warm]</span>'))
    assert "<img" not in md(page, "<img src=x onerror=alert(1)> **<i>x</i>**\nSay: <script>") and "<script" not in md(page, "Say: <script>")
    assert md(page, "5 * 3 * 2 stays") == "<p>5 * 3 * 2 stays</p>"


def test_turns_long_messages_and_links_to_the_script(page):
    page.fill("#wScript", DRAFT + "\n## Your first week\nSay: Ask questions.\n"); page.click("#aiOrb")
    page.evaluate("""n => { C.items = [{role: 'user', text: n}, {role: 'assistant', text: 'Done.'},
        {kind: 'update', changes: [{slide: 's9', title: 'Your first week', kind: 'changed'}, {slide: 's3', title: 'Old', kind: 'removed'}], requests: []},
        {role: 'user', text: 'Thanks'}, {role: 'assistant', text: 'Any time.'}]; render(); }""", "a long note\n" * 12)
    assert page.locator(".ai-turn").count() == 2 and page.locator(".ai-who").count() == 2                  # one label per answer, not one per card
    assert page.locator(".ai-msg.user.cut").count() == 1
    page.click(".ai-more"); assert page.locator(".ai-msg.user.cut").count() == 0 and page.inner_text(".ai-more") == "Show less"
    assert page.locator(".ai-goto").count() == 1                                                          # a removed slide has nowhere to go
    page.evaluate("CM.foldAll(scriptEditor)"); page.click(".ai-goto")
    got = page.evaluate("(s => [s.sliceDoc(s.selection.main.from, s.selection.main.to), CM.foldedRanges(s).size])(scriptEditor.state)")
    assert got == ["## Your first week", 2]                                                               # found by its heading though its number moved; unfolded
