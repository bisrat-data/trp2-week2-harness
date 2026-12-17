# Final 2: the delivery harness as one linux/amd64 image. Sim Hours runs it in its sandbox.
# Build on the laptop:  docker buildx build --platform linux/amd64 -t trp2-harness:final --load .
FROM python:3.12-slim

RUN apt-get update && apt-get install -y --no-install-recommends git ca-certificates \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Code only: .dockerignore keeps runs/, evidence/, secrets and git history out of the image.
COPY harness ./harness
COPY product_template ./product_template
COPY checks ./checks

ENV PYTHONUNBUFFERED=1 \
    PORT=8080 \
    SIMHOURS_WORKDIR=/work \
    HARNESS_ANY_HOST=1
RUN useradd -m -u 10001 harness && mkdir -p /work && chown harness /work
USER harness

EXPOSE 8080
CMD ["python", "-m", "harness.sandbox"]
