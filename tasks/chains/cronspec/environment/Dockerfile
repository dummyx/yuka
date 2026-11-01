FROM yuka-base:0.2
# The zones step needs the IANA database for zoneinfo; ubuntu:24.04 ships without it.
RUN apt-get update && apt-get install -y --no-install-recommends tzdata \
    && rm -rf /var/lib/apt/lists/* \
    && python3 -c 'import zoneinfo; zoneinfo.ZoneInfo("America/New_York")'
WORKDIR /app
COPY repo/ /app/
RUN git init -q && git add -A && git commit -q -m "baseline: cronspec skeleton"
