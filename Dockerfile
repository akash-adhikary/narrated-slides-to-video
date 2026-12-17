# Narrated Slides Studio as one container: the web Studio (FastAPI), Chromium for recording slides, ffmpeg, and the Kokoro voice.
# Everything the Studio writes goes under /data (mount a volume there). See docs/deploy-coolify.md.
# Layers go from least to most often changed, so a code change rebuilds in seconds.
FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1 \
    HOST=0.0.0.0 PORT=8765 HTML2MP4_NO_BROWSER=1 \
    HTML2MP4_OUTPUT=/data/videos HTML2MP4_MODULES=/data/modules HTML2MP4_CONFIG=/data/config \
    HTML2MP4_CACHE=/data/cache HTML2MP4_MEDIA=/data/media HTML2MP4_BRAND=/data/brand \
    PLAYWRIGHT_BROWSERS_PATH=/opt/ms-playwright

# ffmpeg (video and audio), curl (health check), fonts for slides and captions, libsndfile (audio files)
RUN apt-get update && apt-get install -y --no-install-recommends \
        ffmpeg curl ca-certificates libsndfile1 \
        fonts-dejavu-core fonts-liberation fonts-noto-core fonts-noto-color-emoji \
    && rm -rf /var/lib/apt/lists/*

# The user the Studio runs as; /data is the only place it writes, /opt/models holds the voice model
RUN useradd --create-home --uid 1000 studio && mkdir -p /data /opt/models && chown studio:studio /data /opt/models

WORKDIR /app

# 1. Python dependencies. PyTorch from its CPU-only index (no GPU here, and far smaller).
#    docker/constraints.txt fixes every version, so a new release of a library can't break a build.
COPY pyproject.toml docker/constraints.txt ./
RUN pip install torch -c constraints.txt --index-url https://download.pytorch.org/whl/cpu \
 && python -c "import tomllib; print('\n'.join(tomllib.load(open('pyproject.toml','rb'))['project']['dependencies']))" > /tmp/requirements.txt \
 && pip install -r /tmp/requirements.txt -c constraints.txt \
 && rm /tmp/requirements.txt

# 2. Headless Chromium (all the Studio uses) and the system libraries it needs, for recording the slides
RUN python -m playwright install --with-deps --only-shell chromium && rm -rf /var/lib/apt/lists/*

# 3. The voice model and voices, baked in so the first video doesn't wait for a download (owned by the Studio's user, no copy)
COPY src/html2mp4/prefetch.py /tmp/prefetch.py
USER studio
RUN HF_HOME=/opt/models/hf python /tmp/prefetch.py
USER root

# 4. The Studio itself
COPY README.md LICENSE ./
COPY src ./src
RUN pip install --no-deps . && rm -rf /app/src /app/build
COPY --chmod=755 docker/entrypoint.sh /usr/local/bin/studio-entrypoint

USER studio
# Downloads made while running (background removal's model) go to the data volume and survive redeploys
ENV HF_HOME=/data/cache/hf
VOLUME ["/data"]
EXPOSE 8765

HEALTHCHECK --interval=30s --timeout=5s --start-period=60s --retries=3 \
    CMD curl -fsS "http://127.0.0.1:${PORT}/healthz" || exit 1

# One process, one worker: design and video jobs live in its memory
CMD ["studio-entrypoint"]
