FROM node:22-alpine AS sdk
WORKDIR /sdk
RUN npm pack --ignore-scripts @superset-ui/embedded-sdk@0.4.0 \
    && tar -xzf superset-ui-embedded-sdk-0.4.0.tgz

FROM apache/superset:6.0.0
USER root
COPY requirements.txt /opt/seduc/requirements.txt
RUN uv pip install --python /app/.venv/bin/python -r /opt/seduc/requirements.txt
COPY superset_config.py /opt/seduc/superset_config.py
COPY scripts /opt/seduc/scripts
COPY assets /opt/seduc/assets
COPY web /opt/seduc/web
COPY --from=sdk /sdk/package/bundle/index.js /opt/seduc/web/sdk.js
USER superset

ENV SUPERSET_CONFIG_PATH=/opt/seduc/superset_config.py
