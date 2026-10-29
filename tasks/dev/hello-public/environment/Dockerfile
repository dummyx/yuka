# Harbor's singularity backend takes the container workdir from a Dockerfile WORKDIR
# (not from task.toml) and defaults to /app, which python:3.12-slim does not have.
# docker_image in task.toml still selects the prebuilt image; this file only declares WORKDIR.
FROM python:3.12-slim
WORKDIR /root
