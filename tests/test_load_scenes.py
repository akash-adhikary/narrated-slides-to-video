import pytest
from html2mp4.cli import ConversionError, load_scenes

PAGE = '<div id="frame"><div id="stage"><section id="s0"></section><section id=\'s1\'></section></div></div><script>{js}</script>'


def load(js): return load_scenes(PAGE.format(js=js))


def test_compact_javascript():
    assert load("var scenes = [{id:'s0', chunks:[\"Hi.\"]}, {id:'s1', hold:2, chunks:[\"Bye.\"]}];") == [
        {"id": "s0", "chunks": ["Hi."]}, {"id": "s1", "chunks": ["Bye."], "hold": 2.0}]


def test_pretty_printed_json_with_extra_keys_inside_a_function():
    js = '(function(){ var scenes = [\n {\n  "id": "s0",\n  "title": true,\n  "chunks": [\n   "One, two.",\n   "Say \\"hi\\"."\n  ]\n },\n {"id": "s1", "chunks": ["Two."]}\n];\n scenes.forEach(f); })();'
    assert load(js) == [{"id": "s0", "chunks": ["One, two.", 'Say "hi".']}, {"id": "s1", "chunks": ["Two."]}]


@pytest.mark.parametrize("decl", ["const scenes =", "let scenes =", "window.scenes =", "scenes ="])
def test_other_declarations_and_trailing_commas(decl):
    assert load(decl + " [{id:'s0', chunks:['It\\'s ];', 'ok',],}, // note\n];")[0]["chunks"] == ["It's ];", "ok"]


def test_errors():
    with pytest.raises(ConversionError, match="narration script"): load("var x = 1;")
    with pytest.raises(ConversionError, match="empty"): load("var scenes = [{id:'s0', chunks:[]}];")
    with pytest.raises(ConversionError, match="no element"): load("var scenes = [{id:'zz', chunks:['a']}];")
