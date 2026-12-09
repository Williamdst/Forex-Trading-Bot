FROM python:3.12-slim

ENV TZ=America/New_York

RUN apt-get update && apt-get install -y nodejs npm tzdata curl

# Install Claude Code
RUN npm install -g @anthropic-ai/claude-code

# Latest releases available at https://github.com/aptible/supercronic/releases
ENV SUPERCRONIC_URL=https://github.com/aptible/supercronic/releases/download/v0.2.52/supercronic-linux-arm64 \
    SUPERCRONIC_SHA1SUM=142ec4bf0bbea1aef833ff03a2e720734d3e6d3f \
    SUPERCRONIC=supercronic-linux-arm64

RUN curl -fsSLO "$SUPERCRONIC_URL" \
 && echo "${SUPERCRONIC_SHA1SUM}  ${SUPERCRONIC}" | sha1sum -c - \
 && chmod +x "$SUPERCRONIC" \
 && mv "$SUPERCRONIC" "/usr/local/bin/${SUPERCRONIC}" \
 && ln -s "/usr/local/bin/${SUPERCRONIC}" /usr/local/bin/supercronic

# Install your python packages from setup.py
COPY setup.py /deps/setup.py
RUN pip install /deps

# Non-root user (Claude requires this for unattended runs)
RUN useradd -m runner
WORKDIR /app
COPY . /app
RUN chown -R runner:runner /app
USER runner

CMD ["supercronic", "-passthrough-logs", "/app/crontab"]