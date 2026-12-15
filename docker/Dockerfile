# syntax=docker/dockerfile:1
# Test-runner image: Microsoft's Playwright image (Chromium, Firefox, WebKit and their system
# libraries at the builds playwright==1.63.0 expects). Pinned by DIGEST: every build starts from
# the same bytes; update deliberately (Dependabot), never through a moved tag.
#
#   docker build -f docker/Dockerfile -t bddkit:local .
#   docker run --rm --init --ipc=host --read-only --tmpfs /tmp:exec --env-file .env \
#       -v "$PWD/reports:/work/reports" bddkit:local --project blazedemo -n 4 --browser firefox
FROM mcr.microsoft.com/playwright/python:v1.63.0-noble@sha256:72bd171a9ffc2b4b59532aaa6210e21014d07093120dc25528870c0b840da1f0

LABEL org.opencontainers.image.title="bddkit" \
      org.opencontainers.image.description="Generic BDD + Playwright test runner for many websites"

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    HOME=/tmp

WORKDIR /work

# Dependencies first: rebuilt only when requirements.txt changes.
COPY requirements.txt .
RUN pip install -r requirements.txt && python -m playwright --version

COPY . .

# Non-root: the image's pwuser (uid 1001 = GitHub's runner user, so reports/ stays writable).
RUN mkdir -p /work/reports && chown pwuser:pwuser /work/reports
USER pwuser

# Arguments after the image name are pytest arguments.
ENTRYPOINT ["python", "-m", "pytest", "-p", "no:cacheprovider"]
CMD ["-n", "4"]
