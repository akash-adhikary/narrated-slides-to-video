"""Packs of shared pictures: added once, by themselves, without crowding out or replacing anything."""
import io, json
from PIL import Image
from html2mp4 import media


def pack(d, version=1, names=("Huel", "Navan")):
    d.mkdir(parents=True, exist_ok=True); items = []
    for n in names:
        for on, tail in (("light", ""), ("dark", " (white)")):
            f = f"{n.lower()}{'-white' if tail else ''}.png"; Image.new("RGBA", (40, 20), (255, 255, 255, 120)).save(d / f); items.append({"file": f, "name": f"{n} logo{tail}", "description": "x", "company": n, "on": on})
    (d / "pack.json").write_text(json.dumps({"format": "html2mp4.pack", "schema": 1, "id": "p", "version": version, "name": "Customer logos", "kind": "logo", "items": [*items, {"file": "../../secret.png", "name": "Evil"}]})); return d


def test_a_pack_is_added_once_and_respects_what_people_did(tmp_path, monkeypatch):
    monkeypatch.setattr(media, "MEDIA", tmp_path / "m"); b = io.BytesIO(); Image.new("RGB", (9, 9)).save(b, "PNG"); mine = media.add(b.getvalue(), "n.png", name="Navan logo"); d = pack(tmp_path / "p")
    assert media.load_packs([d]) == {"Customer logos": 3} and media.get("Navan logo")["id"] == mine["id"] and media.get("Huel logo (white)")["kind"] == "logo" and media.get("Evil") is None
    media.delete(media.get("Huel logo")["id"]); assert media.load_packs([d]) == {} and media.load_packs([pack(d, 2, ("Huel", "Navan", "Lyft"))]) == {"Customer logos": 2}
    assert media.get("Huel logo") is None and media.get("Lyft logo")                                        # deleted stays deleted, new ones arrive
    (tmp_path / "bad").mkdir(); (tmp_path / "bad" / "pack.json").write_text("{"); assert media.load_packs([tmp_path / "bad"]) == {}


def test_a_big_pack_does_not_crowd_out_the_library(tmp_path, monkeypatch):
    monkeypatch.setattr(media, "MEDIA", tmp_path / "m"); media.load_packs([pack(tmp_path / "p", names=[f"Company{i}" for i in range(30)])]); b = io.BytesIO(); Image.new("RGB", (9, 9)).save(b, "PNG"); media.add(b.getvalue(), "n.png", name="Our office")
    t = media.catalog_text(); assert "“Our office”" in t and t.count("\n- Company") == 30 and "“Company29 logo (white)” (ID company29-logo-white, 40×20, for dark backgrounds)" in t and t.index("Our office") < t.index("Company0")
