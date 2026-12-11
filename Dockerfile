# Spec 050: image for Glama's discovery checks (and trusted models). Not a user install route: the viewer binds
# 127.0.0.1 inside the container. Dependencies come from uv.lock exactly. Checked by .github/workflows/docker.yml.
FROM ghcr.io/astral-sh/uv:0.13.5 AS uv

FROM python:3.12-slim@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016

COPY --from=uv /uv /usr/local/bin/uv
# Native libraries the OCP import asks for (found by building: spec 050 approach).
RUN apt-get update && apt-get install -y --no-install-recommends libgl1 && rm -rf /var/lib/apt/lists/*
ENV UV_PROJECT_ENVIRONMENT=/opt/venv UV_PYTHON_DOWNLOADS=never UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy

WORKDIR /src
# Dependencies first (cached layer), then the package, both from the lock file.
COPY pyproject.toml uv.lock README.md LICENSE ./
RUN uv sync --frozen --no-dev --no-editable --no-install-project
COPY instacad ./instacad
RUN uv sync --frozen --no-dev --no-editable && rm -rf /root/.cache

RUN useradd --create-home --uid 10001 instacad && mkdir -p /work/.tmp && chown -R instacad:instacad /work
USER instacad
WORKDIR /work
# Every runtime write stays in /work: temp files, and caches such as ezdxf's font cache (found by docker diff).
ENV PATH=/opt/venv/bin:$PATH TMPDIR=/work/.tmp HOME=/work XDG_CACHE_HOME=/work/.cache PYTHONUNBUFFERED=1

CMD ["instacad-mcp"]
