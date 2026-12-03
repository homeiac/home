# Base is supplied as an immutable, registry-verified Ray/Python digest by CI.
ARG BASE_IMAGE
FROM ${BASE_IMAGE}
ARG ACCELERATOR=cpu
USER root
RUN apt-get update && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
      ffmpeg mesa-va-drivers libva-drm2 libgl1 libglib2.0-0 libpq5 \
    && rm -rf /var/lib/apt/lists/*
# Keep Ray's matching interpreter and dependencies; isolate Daft packages from
# the base environment. The immutable image captures all resolved dependencies.
RUN python -m venv --system-site-packages /opt/daft-venv
ENV PATH="/opt/daft-venv/bin:${PATH}"
RUN printf '#!/opt/daft-venv/bin/python\nfrom ray.scripts.scripts import main\nif __name__ == "__main__": main()\n' > /opt/daft-venv/bin/ray \
    && chmod 755 /opt/daft-venv/bin/ray
COPY image-requirements.txt /opt/daft-image-requirements.txt
# BuildKit's RUN telemetry socket is not an application exporter endpoint.
# Runtime pods supply their real collector URL separately.
RUN python -m pip install --no-cache-dir -r /opt/daft-image-requirements.txt \
    && if [ "$ACCELERATOR" = cuda ]; then python -m pip install --no-cache-dir cupy-cuda12x==13.6.0; fi \
    && python -c 'import os; [os.environ.pop(k) for k in list(os.environ) if k.startswith("OTEL_")]; import av,daft,paramiko,psycopg,ray; print(daft.__version__,av.__version__,ray.__version__)' \
    && python -m pip freeze > /opt/daft-image-installed.txt
ENV DAFT_IMAGE_PREINSTALLED=1 DO_NOT_TRACK=true RAY_USAGE_STATS_ENABLED=0
USER ray
