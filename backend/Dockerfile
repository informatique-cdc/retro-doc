# Dynamic python image to use
ARG PYTHON_IMAGE=python:3.13.18-slim

FROM ${PYTHON_IMAGE}

# Extra entries prepended to the path for base images that don't expose Python on it
ARG PATH_PREFIX=""
ENV PATH="${PATH_PREFIX}${PATH}"

# Patch the base image as root, it may run as an unprivileged user
USER 0

# Apply the Debian security updates released since the base image was built and upgrade its pip
RUN apt-get update -qq \
    && DEBIAN_FRONTEND=noninteractive apt-get upgrade -y -qq \
        -o Dpkg::Options::=--force-confdef -o Dpkg::Options::=--force-confold \
    && rm -rf /var/lib/apt/lists/* \
    && pip install --disable-pip-version-check --no-cache-dir --root-user-action=ignore -q "pip==26.3"

# Restore the base image user unchanged
# hadolint ignore=DL3066
USER ${USER_NAME:-root}

# Set the working directory inside the container
WORKDIR /app/

# Dynamic uv version to use
ARG UV_VERSION=0.13.10

# Install uv
RUN pip install --disable-pip-version-check --no-cache-dir --root-user-action=ignore -q "uv==${UV_VERSION}"

# Place executables in the environment at the front of the path
ENV PATH="/app/.venv/bin:$PATH"

# Copy the dependency files
COPY pyproject.toml uv.lock .python-version ./

# Install dependencies using uv
ARG UV_PYTHON_DOWNLOADS
RUN uv sync --frozen --compile-bytecode --link-mode=copy --no-cache --no-dev -q

# Bake the tiktoken encodings into the image so they are never downloaded at runtime
# hadolint ignore=DL3064
ENV TIKTOKEN_CACHE_DIR=/app/.tiktoken
RUN python -c "import tiktoken; [tiktoken.get_encoding(e) for e in ('cl100k_base',)]"

# Copy the application code
COPY . .

# Make httpx read the system trust store instead of certifi
ENV SSL_CERT_FILE=/etc/ssl/certs/ca-certificates.crt

# Clear the on-prem proxy set by the base image, unreachable from Azure App Service
ENV http_proxy="" https_proxy="" HTTP_PROXY="" HTTPS_PROXY="" no_proxy="" NO_PROXY=""

# Inform on which port the app will run
EXPOSE 8000

# Run the FastAPI application with Uvicorn
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--timeout-keep-alive", "300", "--workers", "2"]