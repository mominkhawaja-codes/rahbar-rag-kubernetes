# RAHBAR evaluator image (Assignment 03, Parts B, C and F2): runs the Part B suite against an API
# and Chroma, and the Part C release gate, as a Kubernetes Job.
# Build context: the repository root, with this file selected:
#   docker build -f eval/Dockerfile --build-arg GIT_COMMIT=$(git rev-parse HEAD) -t rahbar-eval:<commit> .
# The allow-list in eval/Dockerfile.dockerignore keeps documents, indexes, results and keys out.
#
# Same base, user and layering as api/Dockerfile. Runs as UID/GID 10001 and needs no write access to
# the image: bytecode is off, and the Job writes only to EVAL_RESULTS_DIR (the results volume) and /tmp.
# No secret is baked in; the evaluator calls the API, which holds the model key.

FROM python:3.12.16-slim-bookworm@sha256:935c3c5b12357a7e10caa9c1e6ca5692344d97cf229832ef584be2cec9fc03df AS build
ENV PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1
WORKDIR /build
COPY eval/requirements.txt .
RUN pip install --prefix=/install -r requirements.txt

FROM python:3.12.16-slim-bookworm@sha256:935c3c5b12357a7e10caa9c1e6ca5692344d97cf229832ef584be2cec9fc03df
ARG GIT_COMMIT=unknown
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 ANONYMIZED_TELEMETRY=False \
    GIT_COMMIT=${GIT_COMMIT} \
    EVAL_RESULTS_DIR=/data/results EVAL_GATE_CONFIG_DIR=/etc/rahbar/release-gate \
    EVAL_GOLDEN=/app/eval/golden/golden-pre-e4.jsonl
RUN apt-get update \
 && apt-get upgrade -y --no-install-recommends \
 && rm -rf /var/lib/apt/lists/* \
 && groupadd --system --gid 10001 rahbar \
 && useradd --system --uid 10001 --gid rahbar --no-create-home rahbar
COPY --from=build /install /usr/local
WORKDIR /app
# the layout of the repository, because eval/suite finds the API and indexer code relative to it
COPY api/app/ ./api/app/
COPY indexer/pipeline/ ./indexer/pipeline/
COPY eval/*.py eval/release-gate.yaml eval/embedding_pairs.yaml eval/cache_pairs.yaml ./eval/
COPY eval/suite/ ./eval/suite/
COPY eval/tools/ ./eval/tools/
COPY eval/golden.jsonl ./eval/golden.jsonl
# the frozen 38-question Batch B population of the Part B and C evidence (SHA-256 3714e5fd...)
COPY eval/results/part-e/e3-drift/golden-pre-e4.jsonl ./eval/golden/golden-pre-e4.jsonl
USER 10001
ENTRYPOINT ["python", "/app/eval/job.py"]
CMD ["--help"]
