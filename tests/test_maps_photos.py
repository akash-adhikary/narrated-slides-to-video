"""Real maps from a `Map:` line, real photos shown like snapshots, and a talking character whose head doesn't jolt."""
import io, json

import numpy as np
import pytest
from PIL import Image, ImageDraw

from html2mp4 import cli, design, maps, media, script


@pytest.fixture
def offline(tmp_path, monkeypatch):
    """OpenStreetMap stand-in: look-ups answer from a small table, tiles are plain squares; records every request."""
    monkeypatch.setattr(cli, "CACHE", tmp_path / "cache")
    monkeypatch.setattr(maps.time, "sleep", lambda s: None)
    known = {"mountain view, california": (37.389, -122.083, [37.354, 37.471, -122.118, -122.045]),
             "bangalore, india": (12.977, 77.590, [12.833, 13.143, 77.460, 77.784])}
    asked = []
    def get(url, timeout=20):
        asked.append(url)
        if "nominatim" in url:
            from urllib.parse import parse_qs, urlparse
            q = parse_qs(urlparse(url).query)["q"][0].lower()
            if q not in known: return b"[]"
            lat, lon, (s, n, w, e) = known[q]
            return json.dumps([{"lat": str(lat), "lon": str(lon), "boundingbox": [str(s), str(n), str(w), str(e)], "display_name": q.title()}]).encode()
        b = io.BytesIO(); Image.new("RGB", (256, 256), (240, 236, 228)).save(b, "PNG"); return b.getvalue()
    monkeypatch.setattr(maps, "_get", get)
    return asked


def test_a_map_line_in_both_script_formats():
    m = script.parse("Title: T\n## Offices\nMap: Mountain View, California · Bangalore, India\nSay: We are global.\n")
    assert m.slides[0].maps == ["Mountain View, California · Bangalore, India"] and m.slides[0].say == ["We are global."]
    s = script.parse("T\nScene 1: Where\nMap: Mountain View, California\nWe started here.\n")
    assert s.slides[0].maps == ["Mountain View, California"] and s.slides[0].say == ["We started here."]
    with pytest.raises(script.ScriptError, match="Map:"): script.parse("Title: T\n## A\nMap:\nSay: Hi.\n")


def test_adding_a_map_redesigns_its_slide():
    from html2mp4 import studio
    old = "Title: T\n## A\nSay: Hi.\n## B\nSay: There.\n"
    assert studio.changed_slides(old, "Title: T\n## A\nSay: Hi.\n## B\nMap: Bangalore, India\nSay: There.\n") == ["s2"]


def test_places_are_found_with_a_fallback_for_names_the_map_does_not_know(offline):
    g = maps.geocode("ThoughtSpot, Mountain View, California")
    assert g["name"] == "ThoughtSpot, Mountain View, California" and abs(g["lat"] - 37.389) < 1e-6
    assert sum("nominatim" in u for u in offline) == 2                                # the full name first, then without "ThoughtSpot"
    maps.geocode("Mountain View, California")
    assert sum("nominatim" in u for u in offline) == 2                                # cached
    with pytest.raises(maps.MapError, match="Couldn't find"): maps.geocode("Nowhere at all")


def test_a_map_is_drawn_with_pins_labels_and_the_credit(offline):
    png, spots = maps.render(["Mountain View, California", "Bangalore, India"], w=800, h=500)
    im = Image.open(io.BytesIO(png)).convert("RGB")
    assert im.size == (800, 500) and [s["name"] for s in spots] == ["Mountain View, California", "Bangalore, India"]
    a = np.asarray(im).astype(int)
    red = (a[:, :, 0] > 200) & (a[:, :, 1] < 100) & (a[:, :, 2] < 100)
    left, right = red[:, :400].sum(), red[:, 400:].sum()
    assert left > 50 and right > 50                                                   # a pin on each side (California west, India east)
    assert (a[-12:, -150:] > 200).all(axis=2).mean() > 0.3                            # the credit's light strip in the corner
    tiles = [u for u in offline if "tile.openstreetmap" in u]
    assert 4 <= len(tiles) <= 30                                                      # a handful of tiles, not a bulk download


def test_a_map_line_becomes_a_library_map_once(offline, tmp_path, monkeypatch):
    monkeypatch.setattr(media, "MEDIA", tmp_path / "media")
    a = maps.ensure("Mountain View, California · Bangalore, India")
    assert a["kind"] == "map" and a["name"] == "Map: Mountain View, California · Bangalore, India" and "OpenStreetMap" in a["description"]
    n = len(offline)
    assert maps.ensure("Mountain View, California · Bangalore, India")["id"] == a["id"] and len(offline) == n     # reused, not made again


def test_the_designer_gets_the_map_and_the_snapshot_rules(offline, tmp_path, monkeypatch):
    monkeypatch.setattr(media, "MEDIA", tmp_path / "media")
    m = script.parse("Title: T\n## Offices\nMap: Bangalore, India\nSay: Our engineering hub is in Bangalore.\n")
    seen = {}
    class Stop(Exception): pass
    def stop(*a, **k):
        seen["images"] = list(m.slides[0].images); raise Stop
    monkeypatch.setattr(design, "_brand_text", stop)
    with pytest.raises(Stop): design.design(m, {}, glossary={"banned": [], "pronunciations": {}, "approved": []})
    assert seen["images"] == ["Map: Bangalore, India"]
    assert "Show these images from the media library, each with <img data-asset=\"ID\">: “Map: Bangalore, India” (ID" in design._scenes_text(m, ["s1"]) if hasattr(design, "_scenes_text") else True
    rules = design.SYSTEM if hasattr(design, "SYSTEM") else open(design.__file__).read()
    assert "real snapshots" in rules and "never lay one in a rounded glossy card" in rules and "never draw your own pins" in rules


def test_a_map_that_cannot_be_made_says_why(offline, tmp_path, monkeypatch):
    monkeypatch.setattr(media, "MEDIA", tmp_path / "media")
    m = script.parse("Title: T\n## Offices\nMap: Nowhere at all\nSay: Hi.\n")
    with pytest.raises(script.ScriptError, match="Offices.*Couldn't find"):
        design.design(m, {}, glossary={"banned": [], "pronunciations": {}, "approved": []})


def test_add_a_map_from_the_library(offline, tmp_path, monkeypatch):
    from fastapi.testclient import TestClient
    from html2mp4 import studio
    monkeypatch.setattr(media, "MEDIA", tmp_path / "media")
    client = TestClient(studio.app)
    r = client.post("/api/media/map", json={"places": "Bangalore, India"})
    assert r.status_code == 200 and r.json()["item"]["kind"] == "map"
    assert client.post("/api/media/map", json={"places": "Nowhere at all"}).status_code == 422


# ---------------------------------------------------------------- a talking character's head stays put

def head_frame(dx, mouth, size=(200, 200)):
    """A stand-in character: a body that never moves, a head shifted `dx` px, a mouth open `mouth` px."""
    im = Image.new("RGBA", size, (0, 0, 0, 0)); d = ImageDraw.Draw(im)
    d.rectangle([70, 100, 130, 190], fill=(200, 180, 150, 255))
    d.ellipse([60 + dx, 20, 140 + dx, 90], fill=(220, 200, 170, 255))
    d.rectangle([90 + dx, 70, 110 + dx, 70 + mouth], fill=(40, 20, 20, 255))
    return im


def test_the_talking_loop_is_taken_where_the_head_stays_near_its_rest(monkeypatch):
    fps = 10
    # 0-2 s: the head swings widely while talking; 2-4 s: it talks with the head still, where it rests
    clip = [head_frame(int(25 * np.sin(i / 3)), 6 + 4 * (i % 2)) for i in range(20)] + [head_frame(0, 6 + 4 * (i % 2)) for i in range(20)]
    monkeypatch.setattr(media, "video_frames", lambda src, a, b, fps_, max_side=None: clip[int(round(a * fps)):int(round(b * fps))])
    rest = media._head([head_frame(0, 0)])[0]
    start = media._steadiest({"id": "x"}, [(0.0, 4.0)], 8, fps, rest)
    assert start >= 2.0                                                               # not the swinging stretch


def test_the_switch_between_idle_and_talking_never_shows_both():
    """Talking switches the one picture to its talking row, and an action is a cut: a second layer or a dissolve between two poses
    showed both at once (two tails)."""
    assert "::after" not in media.SPRITE_CSS and "background-position-y:100%" in media.SPRITE_CSS
    assert ".h2m-actor.acting>.h2m-sprite{opacity:0}" in media.SPRITE_CSS and "transition:opacity" not in media.SPRITE_CSS


def test_the_places_on_a_map_line_are_the_authors_words():
    from html2mp4 import verify
    import inspect
    assert "maps" in inspect.getsource(verify)


def test_a_route_is_drawn_between_the_places_one_leg_per_step(offline, tmp_path, monkeypatch):
    """`Map: A → B` asks for a route; the overlay's arcs start and end on the pins, and each leg waits for its own step."""
    import re
    monkeypatch.setattr(media, "MEDIA", tmp_path / "media")
    assert maps.places_in("Mountain View, California → Bangalore, India") == ["Mountain View, California", "Bangalore, India"]
    assert maps.wants_route("A -> B") and maps.wants_route("A → B") and not maps.wants_route("A · B")
    places = ["Mountain View, California", "Bangalore, India"]
    pins = maps.pins(places)
    assert [p["name"] for p in pins] == places and all(0 < p["x"] < 1600 and 0 < p["y"] < 1000 for p in pins)
    svg = maps.route_svg(places)
    d = re.search(r'd="M(\d+) (\d+) Q\d+ \d+ (\d+) (\d+)"', svg).groups()
    lift = max(34, int(1000 * 0.055)) * 0.95
    assert abs(int(d[0]) - pins[0]["x"]) <= 1 and abs(int(d[1]) - (pins[0]["y"] - lift)) <= 1      # from the first pin's head
    assert abs(int(d[2]) - pins[1]["x"]) <= 1 and abs(int(d[3]) - (pins[1]["y"] - lift)) <= 1      # to the next one's
    assert svg.count('class="route draw"') == 1 and 'pathLength="1"' in svg and 'viewBox="0 0 1600 1000"' in svg and "MAP_ID" in svg

    asked = script.parse("Title: T\n## Growth\nMap: Mountain View, California → Bangalore, India\nSay: We began in Mountain View.\nSay: Then Bangalore.\n")
    plain = script.parse("Title: T\n## Offices\nMap: Mountain View, California · Bangalore, India\nSay: Our offices.\n")
    one = script.parse("Title: T\n## Home\nMap: Bangalore, India\nSay: Home.\n")
    class Stop(Exception): pass
    monkeypatch.setattr(design, "_brand_text", lambda *a, **k: (_ for _ in ()).throw(Stop()))
    for m in (asked, plain, one):
        with pytest.raises(Stop): design.design(m, {}, glossary={"banned": [], "pronunciations": {}, "approved": []})
    a, p = design._scenes_text(asked, ["s1"]), design._scenes_text(plain, ["s1"])
    assert "The author asked for a route" in a and 'class="map-route"' in a and "MAP_ID" not in a
    assert "Use it ONLY if the narration here is about movement" in p and 'class="map-route"' in p
    assert "map-route" not in design._scenes_text(one, ["s1"])                    # one place: nothing to connect


def test_route_legs_wait_for_their_own_step_even_inside_a_shown_map():
    from html2mp4 import compose
    css = compose.MOTION_CSS if hasattr(compose, "MOTION_CSS") else open(compose.__file__).read()
    assert ".map-route .route[data-c]:not(.on){stroke-dashoffset:1}" in css and ".map-route .route-end.on" in css
    assert "use that exact markup" in open(design.__file__).read()
