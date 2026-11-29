# star-pass Container
#
# The Slack and full targets use the same base image, Python version and
# system packages:
#
#   docker build --target slack -t star-pass:slack .
#   docker build -t star-pass .
#
# The full target must be last. 'compose.yaml' and the build workflow do
# not set a target, so Docker builds the last stage.

# The base for both targets. Each target installs its own packages. The
# base image uses a digest because its tag can change. Dependabot
# updates the digest.
FROM python:3.14-slim@sha256:a2b82f3c48559aa0a8446d9af49826b6e2b2016f4cd2afabfe6013ec53729170 AS base

# Set the working directory
WORKDIR /app

# Copy the Python pip requirements files. 'requirements.txt' reads the
# other two files.
COPY requirements/requirements_core.txt requirements/requirements_core.txt
COPY requirements/requirements_service.txt \
     requirements/requirements_service.txt
COPY requirements/requirements.txt requirements/requirements.txt

# Upgrade pip once, above both targets
RUN python -m pip install --no-cache-dir --upgrade pip

# Set the PYTHONPATH environment variable
ENV PYTHONPATH=/app

# Create the user for both targets.  Do not change the UID or the GID,
# because existing volumes use them.
#
# Each target sets 'USER' after it installs its packages as root.
# The last user must not be root (DL3002).
RUN groupadd --gid 1000 starpass && \
    useradd --uid 1000 --gid 1000 --no-log-init --create-home starpass

# The image for the scheduled Slack summary. You can also use it to run
# the summary by hand.
#
# It installs only the core requirements, which do not include
# 'fastapi', 'uvicorn' or 'httpx2'. '__main__.py -s' must not import
# them.
#
# It does not need 'web/' or '/data', because the summary has no web UI
# or database.
FROM base AS slack

# Install the requirements every way in needs
RUN python -m pip install --no-cache-dir -r requirements/requirements_core.txt && \
    rm -rf requirements

# Copy the /app directory to the image
COPY /app /app

# Copy the data models, which 'star_pass._defaults' finds in
# '<app>/../models'.
COPY /models /models

# Let every user read these files. 'COPY' keeps the file modes from the
# build directory, where some directories may have a mode of 0700.
#
# 'X' adds the execute permission only to directories and to files that
# already have it.
RUN chmod -R a+rX /app /models

# The summary does not write any files, so it does not need to run as
# root.
USER starpass

# By default, create the message without posting it. The scheduled
# workflow uses its own command.
CMD ["python", "/app/__main__.py", "-s"]

# The image for the API service, the frontend service and the command
# line.
FROM base AS full

# Install the requirements, which include the core requirements
RUN python -m pip install --no-cache-dir -r requirements/requirements.txt && \
    rm -rf requirements

# Copy the /app directory to the image
COPY /app /app

# Copy the data models, which 'star_pass._defaults' finds in
# '<app>/../models'.
COPY /models /models

# Copy the web UI, which the frontend service finds in '<app>/../web'.
# They must have the same origin, because writes from other origins are
# refused.
COPY /web /web

# Create the directory for the SQLite database and its volume.
#
# Docker copies this directory's owner and mode to an empty volume. If
# an existing volume is owned by root, change its owner or delete it.
#
# SQLite creates the '-wal' and '-shm' files next to the database, so
# the user must be able to write to the directory.
#
# Let every user read the copied files, because 'COPY' keeps the file
# modes from the build directory.
RUN chmod -R a+rX /app /models /web && \
    mkdir -p /data && \
    chown starpass:starpass /data

# The code, the data models and the web UI are owned by root, so this
# user cannot change them.
USER starpass

# By default, show the command line's help. Each service in
# 'compose.yaml' has its own command.
CMD ["python", "/app/__main__.py", "--help"]
