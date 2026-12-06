FROM yuka-base:0.2
WORKDIR /app
COPY repo/ /app/
RUN git init -q && git add -A && git commit -q -m "baseline: ratelimit skeleton"
