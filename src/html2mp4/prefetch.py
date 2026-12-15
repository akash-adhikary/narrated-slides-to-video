"""Download the Kokoro voice model and the voices the Studio offers, so a container starts ready instead of downloading on the
first video. Runs at image build time, before the Studio's own code is copied in (so a code change doesn't download it again),
which is why it imports nothing from html2mp4:

    HF_HOME=/opt/models/hf python prefetch.py

VOICES must list the narrator voices (cli.VOICES) and the character voices' base voices (cli.CHARACTER_VOICES); a test checks it.
Background removal's model (about 375 MB) is left to download on first use, into the data volume.
"""
import sys

VOICES = ["af_bella", "af_heart", "am_fenrir", "am_michael", "am_puck", "bf_emma", "bm_george"]


def main():
    from kokoro import KPipeline
    print(f"prefetch: Kokoro model and {len(VOICES)} voices", flush=True)
    pipes = {}
    for v in VOICES:                                     # voicing one word downloads the model (once) and that voice
        pipe = pipes.setdefault(v[0], KPipeline(lang_code=v[0], repo_id="hexgrad/Kokoro-82M"))
        for _ in pipe("Ready.", voice=v, speed=1.0): pass
    import spacy
    spacy.load("en_core_web_sm")
    print("prefetch: done", flush=True)


if __name__ == "__main__":
    sys.exit(main())
