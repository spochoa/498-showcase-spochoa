FROM node:22-slim

RUN apt-get update -qq \
    && apt-get install -y -qq --no-install-recommends ca-certificates git python3 \
    && rm -rf /var/lib/apt/lists/*
RUN npm install --global @openai/codex@0.166.0
RUN mkdir -p /workspace /codex

WORKDIR /workspace
ENV CODEX_HOME=/codex

CMD ["sleep", "infinity"]

COPY agent/workspace_helper.py /opt/platform/workspace_helper.py
