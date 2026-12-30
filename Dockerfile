# SameRows Blue miner image (Bittensor testnet NetUID 746).
# Repo and packages are baked in at build time, pinned to commit 2c909af.
# No keys or wallets in this image.
FROM python:3.12

ENV PYTHONPATH=/app \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PIP_NO_CACHE_DIR=1

RUN apt-get update \
 && apt-get install -y --no-install-recommends git \
 && rm -rf /var/lib/apt/lists/*

RUN git clone https://github.com/alexowoade/samerows /app \
 && cd /app \
 && git checkout --detach 2c909afa9a5a6169fb59214ee626ee4f33d2aa0a \
 && git log --oneline -1 \
 && pip install -r requirements.txt -r requirements-chain.txt

WORKDIR /app

# Optional extra miner file (e.g. fast_miner.py). Copied into /app if present.
COPY . /tmp/extra/
RUN for f in fast_miner.py railway_compare.py; do if [ -f /tmp/extra/$f ]; then cp /tmp/extra/$f /app/$f; fi; done \
 && rm -rf /tmp/extra

EXPOSE 8091
CMD ["uvicorn", "neurons.miner:app", "--host", "0.0.0.0", "--port", "8091", "--workers", "1"]
