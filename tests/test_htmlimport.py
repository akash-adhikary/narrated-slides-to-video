import re
from html2mp4 import htmlimport, projects
from test_studio import client   # noqa: F401  (the fixture)

PAGE = """<!doctype html><html><head><title>Giving Feedback &amp; More</title></head><body><div id="frame"><div id="stage">
<section class="slide dark title" id="s0"><h1>Giving Feedback</h1></section>
<section class="slide" id="s1"><h2>Why it
matters</h2><p data-c="0">Trust</p></section>
<section class="slide title" id="s2"><h1>Giving Feedback</h1></section>
<section class="slide" id="s3"><p>No heading here</p></section>
</div></div><script>(function(){ var scenes = [
 {"id": "s0", "title": true, "chunks": ["Welcome to the course.", "It has two parts."]},
 {"id": "s1", "chunks": ["Feedback builds trust."]},
 {"id": "s2", "hold": 2, "chunks": ["Part two."]},
 {"id": "s3", "chunks": ["Last slide.", "Thanks."]}
]; })();</script></body></html>"""


def test_script_is_rebuilt_from_the_page():
    text, title = htmlimport.script_from_page(PAGE)
    assert title == "Giving Feedback & More"
    assert text == ("Title: Giving Feedback & More\nSay: Welcome to the course.\nSay: It has two parts.\n\n"
                    "## Why it matters\nSay: Feedback builds trust.\n\n"
                    "## Giving Feedback\nHold: 2\nSay: Part two.\n\n"
                    "## Slide 4\nSay: Last slide.\nSay: Thanks.\n")


def test_a_repeated_heading_is_told_apart():
    text, _ = htmlimport.script_from_page(PAGE.replace("<h2>Why it\nmatters</h2>", "<h2>Giving Feedback</h2>"))
    assert "## Giving Feedback\n" in text and "## Giving Feedback (slide 3)\n" in text


def test_import_opens_a_project_with_the_original_page(client):
    r = client.post("/api/projects/import", files={"file": ("course.html", PAGE.encode(), "text/html")})
    assert r.status_code == 200, r.text
    got = r.json(); assert got["foreign"] and got["title"] == "Giving Feedback & More"
    p = projects.get(got["project"])
    assert len(p["versions"]) == 1 and "kept as they are" in p["versions"][0]["note"]
    assert projects.version_html(got["project"], p["current"]) == PAGE                 # the slides are not touched
    assert p["script"].startswith("Title: Giving Feedback & More")
    page = client.get(f"/api/projects/{got['project']}/module.html").text
    assert re.search(r'id="s2"', page) and "var scenes" in page


def test_a_page_without_narration_is_refused_kindly(client):
    r = client.post("/api/projects/import", files={"file": ("x.html", b"<html><body>hi</body></html>", "text/html")})
    assert r.status_code == 422 and "couldn't be read as a narrated slide module" in r.json()["detail"]
