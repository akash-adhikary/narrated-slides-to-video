"""Documents dropped into the script assistant (PDF, Word, PowerPoint, text): their words, for it to work from. Kept on this computer, beside the
Studio's other working files; the text goes to Claude with the messages that come after it, like anything typed in the chat."""
import io, json, re, uuid, zipfile

from html2mp4 import cli, workspace

KINDS = {".pdf": "PDF", ".docx": "Word document", ".pptx": "PowerPoint", ".txt": "text file", ".md": "text file", ".csv": "table"}
MAX_FILE, MAX_LETTERS, MAX_XML = 25 * 1024 * 1024, 60_000, 40 * 1024 * 1024        # (60,000 letters is about 20 pages: far more than a video can hold)


class DocumentError(ValueError):
    """A document that can't be read, in words for the person."""


def folder():
    """Beside the Studio's working files, or in the signed-in person's own folder in the hosted Studio."""
    return workspace.folder("documents", cli.CACHE / "studio" / "documents")


def _xml(z, name):
    """One part of an Office file. They never declare a document type; one that does could make the reader blow up, so it is refused."""
    from xml.etree import ElementTree
    if z.getinfo(name).file_size > MAX_XML: raise DocumentError("That document is too large to read.")
    data = z.read(name)
    if b"<!DOCTYPE" in data[:4000] or b"<!ENTITY" in data: raise DocumentError("That document has something in it the Studio won't open. Save it again and try once more.")
    return ElementTree.fromstring(data)


def _paragraphs(root):
    out = []
    for p in root.iter():
        if not p.tag.endswith("}p"): continue
        t = "".join((x.text or "") if x.tag.endswith("}t") else "\t" if x.tag.endswith("}tab") else "\n" if x.tag.endswith("}br") else "" for x in p.iter()).strip()
        if t: out.append(t)
    return out


def text_of(raw, filename):
    """The words of a document."""
    ext = "." + filename.lower().rsplit(".", 1)[-1] if "." in filename else ""
    if ext not in KINDS: raise DocumentError(f"“{filename}” isn't something the assistant can use. It takes pictures, SVG, video clips, PDF, Word (.docx), PowerPoint (.pptx) and text files.")
    if len(raw) > MAX_FILE: raise DocumentError(f"“{filename}” is too large (25 MB at most).")
    try:
        if ext == ".pdf":
            from pypdf import PdfReader
            r = PdfReader(io.BytesIO(raw))
            if r.is_encrypted and not r.decrypt(""): raise DocumentError(f"“{filename}” is locked with a password. Save an unlocked copy and drop that.")
            parts, n = [], 0
            for k, page in enumerate(r.pages, 1):
                t = (page.extract_text() or "").strip(); n += len(t)
                if t: parts.append(f"[page {k}]\n{t}")
                if n > MAX_LETTERS: break
            text = "\n\n".join(parts)
        elif ext in (".docx", ".pptx"):
            with zipfile.ZipFile(io.BytesIO(raw)) as z:
                if ext == ".docx": text = "\n".join(_paragraphs(_xml(z, "word/document.xml")))
                else:
                    num = lambda n: int(re.search(r"(\d+)\.xml$", n).group(1)); parts = []
                    for name in sorted((n for n in z.namelist() if re.fullmatch(r"ppt/slides/slide\d+\.xml", n)), key=num):
                        notes = f"ppt/notesSlides/notesSlide{num(name)}.xml"; said = [t for t in _paragraphs(_xml(z, notes)) if not t.isdigit()] if notes in z.namelist() else []
                        parts.append(f"[slide {num(name)}]\n" + "\n".join(_paragraphs(_xml(z, name))) + ("\nSpeaker notes: " + " ".join(said) if said else ""))
                    text = "\n\n".join(parts)
        else:
            try: text = raw.decode("utf-8-sig")
            except UnicodeDecodeError: text = raw.decode("cp1252", "replace")
    except DocumentError: raise
    except Exception: raise DocumentError(f"“{filename}” couldn't be read. Is it a real {KINDS[ext]}? Saving it again often helps.")
    text = re.sub(r"\n{3,}", "\n\n", text.replace("\r\n", "\n").replace("\x00", "")).strip()
    if len(re.sub(r"\[page \d+\]|\s", "", text)) < 20:
        raise DocumentError(f"There are no words to read in “{filename}”" + (": it looks like a scan. Drop pictures of the pages instead, or a version with real text." if ext == ".pdf" else "."))
    return text


def add(raw, filename):
    """Keep a document's words. Returns {id, name, kind, words, cut}."""
    name = re.sub(r"[\x00-\x1f]+", " ", filename.replace("\\", "/").rsplit("/", 1)[-1]).strip()[:120] or "document"; text = text_of(raw, name)
    doc = {"id": uuid.uuid4().hex[:12], "name": name, "kind": KINDS["." + name.lower().rsplit(".", 1)[-1]], "words": len(text.split()), "cut": len(text) > MAX_LETTERS}
    folder().mkdir(parents=True, exist_ok=True); (folder() / f"{doc['id']}.json").write_text(json.dumps({**doc, "text": text[:MAX_LETTERS]}, ensure_ascii=False)); return doc


def get(doc_id):
    if not re.fullmatch(r"[0-9a-f]{12}", str(doc_id)): return None
    try: return json.loads((folder() / f"{doc_id}.json").read_text())
    except (FileNotFoundError, ValueError): return None


def for_assistant(ids):
    """The documents as the assistant is given them: the latest ones first to be kept, within what one message can hold."""
    out, room = [], 2 * MAX_LETTERS
    for d in (get(i) for i in reversed(list(dict.fromkeys(ids))[-6:])):
        if d and len(d["text"]) <= room: out.append(d); room -= len(d["text"])
    return [(d["name"], d["kind"], d["text"], d["cut"]) for d in reversed(out)]
