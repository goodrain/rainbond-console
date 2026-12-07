ARG IMAGE_NAMESPACE=rainbond
ARG VERSION=v6.0.0-release
ARG IMAGE_VERSION=v6.0.0-release
# Python base images, overridable to a mirror (e.g. GHCR) to avoid Docker Hub
# pull-rate limits in CI. Defaults keep pulling from Docker Hub (release builds
# unchanged); dev-build overrides these to a mirror via --build-arg.
ARG PYTHON_BASE=python:3.11.18-trixie@sha256:540a82a61964e04df689de5f0a278cf15e192b5689df41a252f76b46786c6867
ARG PYTHON_SLIM_BASE=python:3.11.18-slim-trixie@sha256:7032841967d07aa3353905945dc186901c89b6b319c61425f4439f677a4a8a34

# Build the reviewed libacl/tar/cp maintenance on the existing native Trixie base.
FROM ${PYTHON_BASE} AS acl-build
WORKDIR /acl-security
COPY build/acl-security/ /acl-security/helpers/
RUN apt-get update && apt-get install -y --no-install-recommends \
    gpgv binutils dpkg-dev gcc make patch libtool pkgconf gettext bison gperf \
    libattr1-dev libselinux1-dev libsystemd-dev libgmp-dev libssl-dev && \
    rm -rf /var/lib/apt/lists/* && \
    python helpers/fetch-inputs.py /acl-security/inputs && \
    python helpers/prepare_source.py /acl-security/inputs /acl-security/source && \
    useradd --system --uid 10001 --user-group --home-dir /acl-security/native-build --no-create-home aclbuild && \
    mkdir /acl-security/native-build && chown 10001:10001 /acl-security/native-build && \
    chown -R 10001:10001 /acl-security/source && \
    runuser -u aclbuild -- sh -ec 'test "$(id -u)" -eq 10001; sh helpers/build-only.sh /acl-security/source /acl-security/native-build/work /acl-security/native-build/out' && \
    mv /acl-security/native-build/out /out && chown -hR 0:0 /out

# Build only the official infocmp functional fix; retain ncurses libraries and databases.
FROM ${PYTHON_BASE} AS ncurses-build
WORKDIR /ncurses-security
COPY build/ncurses-security/ /ncurses-security/helpers/
RUN apt-get update && apt-get install -y --no-install-recommends gpgv binutils dpkg-dev gcc make patch libgpm-dev && \
    rm -rf /var/lib/apt/lists/* && \
    python helpers/fetch_source.py /ncurses-security/source && \
    sh helpers/build.sh /ncurses-security/source/ncurses-6.5-20250216 /ncurses-security/work /out && \
    python helpers/artifact.py record /out /ncurses-security/source/source-provenance.json

# Build only the affected util-linux components from authenticated stable source.
FROM ${PYTHON_BASE} AS util-linux-build
WORKDIR /util-linux-security
COPY build/util-linux-security/ /util-linux-security/helpers/
RUN apt-get update && apt-get install -y --no-install-recommends \
    gpgv binutils dpkg-dev gcc make patch libtool pkgconf gettext bison libselinux1-dev libcryptsetup-dev && \
    rm -rf /var/lib/apt/lists/* && \
    python helpers/verify_source.py /util-linux-security/source && \
    sh helpers/build.sh /util-linux-security/source/util-linux-2.41.6 /util-linux-security/work /out && \
    python helpers/artifact.py record /out /util-linux-security/source/source-identity.json helpers/baseline-components.json

# Build the fixed SQLite library and CLI from checksum-pinned official canonical source.
FROM ${PYTHON_BASE} AS sqlite-build
COPY build/os-security/verify_packages.py /usr/local/share/rainbond-os-security/verify_packages.py
COPY build/os-security/package-locks/ /usr/local/share/rainbond-os-security/package-locks/
COPY build/os-security/curl-package-lock.json /usr/local/share/rainbond-os-security/curl-package-lock.json
COPY build/os-security/install_curl.sh /tmp/install_fixed_curl.sh
RUN sh /tmp/install_fixed_curl.sh build && rm /tmp/install_fixed_curl.sh
COPY build/os-security/mariadb-server-signing-key.asc /usr/local/share/keyrings/rainbond-mariadb-server.asc
COPY build/os-security/mariadb-package-lock.json /usr/local/share/rainbond-os-security/mariadb-package-lock.json
COPY build/os-security/install_mariadb.sh /tmp/install_fixed_mariadb.sh
RUN sh /tmp/install_fixed_mariadb.sh build && rm /tmp/install_fixed_mariadb.sh
WORKDIR /sqlite-security
COPY build/sqlite-security/ /sqlite-security/helpers/
RUN python /sqlite-security/helpers/fetch_source.py /sqlite-security/source && \
    sh /sqlite-security/helpers/build.sh /sqlite-security/source/sqlite-src-3540100 /sqlite-security/work /usr/local /out && \
    readelf -d /out/usr/local/lib/libsqlite3.so.0 | grep -q 'SONAME.*libsqlite3.so.0' && \
    mkdir -p /out/usr/local/share/rainbond-sqlite && \
    cp /sqlite-security/helpers/build.sh /out/usr/local/share/rainbond-sqlite/build-flags.sh && \
    python /sqlite-security/helpers/record_build.py /out/usr/local /sqlite-security/work /sqlite-security/source/source-identity.json

# Build the Helm 3 CLI from its pinned upstream source with security dependency locks.
FROM --platform=$BUILDPLATFORM golang:1.27.4-bookworm AS helm-build
ARG TARGETARCH
ENV GOTOOLCHAIN=local
WORKDIR /src/helm
RUN curl -fsSL https://codeload.github.com/helm/helm/tar.gz/d6c1a0e4027caa6abc7892e7ea9f0cda7447baa3 -o /tmp/helm-source.tar.gz && \
    echo "b31f70ec647bb34c9ae4598956ced2e4d69495539efe1efc4cec9b174445dbc3  /tmp/helm-source.tar.gz" | sha256sum -c - && \
    tar -xzf /tmp/helm-source.tar.gz --strip-components=1 && rm /tmp/helm-source.tar.gz
COPY build/helm-security/go.mod build/helm-security/go.sum ./
RUN test "$(go version | cut -d ' ' -f 3)" = go1.27.4 && \
    CGO_ENABLED=0 GOOS=linux GOARCH=$TARGETARCH go build -mod=readonly -trimpath \
    -ldflags "-s -w -X helm.sh/helm/v3/internal/version.version=v3.22.1-rainbond.1 -X helm.sh/helm/v3/internal/version.gitCommit=d6c1a0e4027caa6abc7892e7ea9f0cda7447baa3 -X helm.sh/helm/v3/internal/version.gitTreeState=dirty" \
    -o /helm ./cmd/helm

# Keep the original PromQL CLI and label transformation, with supported Go dependencies.
FROM helm-build AS promql-build
WORKDIR /src/promql-parser
RUN curl -fsSL https://codeload.github.com/goodrain/promql-parser/tar.gz/a3a9d1ec46bc038d6f98cb783597ee1f2705eada -o /tmp/promql-source.tar.gz && \
    echo "e166bfddd2f18e8744db93f27f5d60f65cfffb17d6dab5dc4f9ed219439e7c62  /tmp/promql-source.tar.gz" | sha256sum -c - && \
    tar -xzf /tmp/promql-source.tar.gz --strip-components=1 && rm /tmp/promql-source.tar.gz
COPY build/promql-security/go.mod build/promql-security/go.sum ./
COPY build/promql-security/compat.patch /tmp/promql-compat.patch
RUN git apply /tmp/promql-compat.patch && \
    CGO_ENABLED=0 GOOS=linux GOARCH=amd64 go build -mod=readonly -trimpath -ldflags "-s -w" -o /out/promql-parser . && \
    CGO_ENABLED=0 GOOS=linux GOARCH=arm64 go build -mod=readonly -trimpath -ldflags "-s -w" -o /out/promql-parser-arm64 .

# Fetch static UI assets independently of Python dependencies.
FROM ${IMAGE_NAMESPACE}/rainbond-ui:${IMAGE_VERSION} AS ui

# Build a stable Python environment independently of application/UI files.
FROM ${PYTHON_BASE} AS dependencies
COPY build/os-security/verify_packages.py /usr/local/share/rainbond-os-security/verify_packages.py
COPY build/os-security/package-locks/ /usr/local/share/rainbond-os-security/package-locks/
COPY build/os-security/curl-package-lock.json /usr/local/share/rainbond-os-security/curl-package-lock.json
COPY build/os-security/install_curl.sh /tmp/install_fixed_curl.sh
RUN sh /tmp/install_fixed_curl.sh build && rm /tmp/install_fixed_curl.sh
COPY build/os-security/mariadb-server-signing-key.asc /usr/local/share/keyrings/rainbond-mariadb-server.asc
COPY build/os-security/mariadb-package-lock.json /usr/local/share/rainbond-os-security/mariadb-package-lock.json
COPY build/os-security/install_mariadb.sh /tmp/install_fixed_mariadb.sh
RUN sh /tmp/install_fixed_mariadb.sh build && rm /tmp/install_fixed_mariadb.sh
COPY --from=sqlite-build /out/usr/local /opt/rainbond-sqlite-fixed
COPY build/sqlite-security/install_fixed.py /tmp/install_fixed_sqlite.py
RUN apt-get update && apt-get install -y --no-install-recommends sqlite3 && \
    rm -rf /var/lib/apt/lists/* && \
    python /tmp/install_fixed_sqlite.py /opt/rainbond-sqlite-fixed && \
    rm -rf /opt/rainbond-sqlite-fixed /tmp/install_fixed_sqlite.py
ARG PYTHONPROXY
WORKDIR /app/ui
ENV PATH="/app/ui/py_venv/bin:$PATH"

# Code and UI changes must not invalidate the installed Python dependencies.
COPY requirements.txt ./
RUN python -m venv --copies /app/ui/py_venv && \
    python -m pip install --no-cache-dir --upgrade pip 'setuptools==84.2.1' 'wheel==0.48.0' && \
    pip install --no-cache-dir --only-binary=pillow -r requirements.txt $PYTHONPROXY

COPY scripts/install_openapi_client.sh scripts/install_openapi_client.sh
RUN bash scripts/install_openapi_client.sh --no-cache-dir $PYTHONPROXY
RUN find /app/ui/py_venv/lib/python3.11/site-packages -depth -type d \( -name __pycache__ -o -name tests \) -exec rm -rf {} + && \
    find /app/ui/py_venv -name '*.pyc' -delete

FROM dependencies AS build-console
COPY . /app/ui
# Linux runtime binaries are supplied by the verified build stage below.
RUN rm -rf /app/ui/bin/darwin /app/ui/build/helm-security /app/ui/build/promql-security /app/ui/build/sqlite-security /app/ui/build/os-security /app/ui/build/util-linux-security /app/ui/build/ncurses-security /app/ui/build/acl-security && \
    rm -f /app/ui/bin/linux/promql-parser /app/ui/bin/linux/promql-parser-arm64
COPY --from=ui /dist /tmp/ui-dist
RUN mv /tmp/ui-dist/index.html /app/ui/www/templates/index.html && \
    rm -rf /app/ui/www/static/dists && \
    mkdir -p /app/ui/www/static/dists && \
    cp -a /tmp/ui-dist/. /app/ui/www/static/dists/ && \
    rm -rf /tmp/ui-dist && \
    python manage.py collectstatic --link --noinput --ignore weavescope-src --ignore drf-yasg --ignore rest_framework && \
    python -m whitenoise.compress --no-brotli static/ && \
    python -m whitenoise.compress --no-brotli www/static/ && \
    rm -rf /app/ui/py_venv

# Keep assets out of the application layer as well. Collected files link to
# their original paths, which are preserved in the runtime image below.
RUN mkdir -p /tmp/runtime-static && \
    mv /app/ui/static /tmp/runtime-static/collected && \
    mv /app/ui/www/static /tmp/runtime-static/source

ARG VERSION
RUN git clone --depth=1 -b main https://github.com/goodrain/rainbond-chart /app/ui/rainbond-chart && \
    rm -rf /app/ui/rainbond-chart/.git && \
    sed -i "s/installVersion: .*/installVersion: $VERSION/" /app/ui/rainbond-chart/values.yaml

# build console image
FROM ${PYTHON_SLIM_BASE}

# Refresh the global Python build tools as well as the application venv.
RUN python -m pip install --no-cache-dir --upgrade 'setuptools==84.2.1' 'wheel==0.48.0'

# OS packages are independent of source code and release metadata.
RUN ln -sf /usr/share/zoneinfo/Asia/Shanghai /etc/localtime && \
	echo 'Asia/Shanghai' >/etc/timezone && \
	apt-get update && apt-get upgrade -y && apt-get --no-install-recommends install -y \
	curl mariadb-client-core sqlite3 libmariadb3 zlib1g && \
  mkdir -p /app/logs /app/data && \
	rm -rf /var/lib/apt/lists/*

COPY build/os-security/verify_packages.py /usr/local/share/rainbond-os-security/verify_packages.py
COPY build/os-security/package-locks/ /usr/local/share/rainbond-os-security/package-locks/
COPY build/os-security/curl-package-lock.json /usr/local/share/rainbond-os-security/curl-package-lock.json
COPY build/os-security/install_curl.sh /tmp/install_fixed_curl.sh
RUN sh /tmp/install_fixed_curl.sh runtime && rm /tmp/install_fixed_curl.sh
COPY build/os-security/mariadb-server-signing-key.asc /usr/local/share/keyrings/rainbond-mariadb-server.asc
COPY build/os-security/mariadb-package-lock.json /usr/local/share/rainbond-os-security/mariadb-package-lock.json
COPY build/os-security/install_mariadb.sh /tmp/install_fixed_mariadb.sh
RUN sh /tmp/install_fixed_mariadb.sh runtime && rm /tmp/install_fixed_mariadb.sh
COPY --from=sqlite-build /out/usr/local /opt/rainbond-sqlite-fixed
COPY build/sqlite-security/install_fixed.py /tmp/install_fixed_sqlite.py
RUN python /tmp/install_fixed_sqlite.py /opt/rainbond-sqlite-fixed && \
    rm -rf /opt/rainbond-sqlite-fixed /tmp/install_fixed_sqlite.py

ARG RELEASE_DESC=
COPY --from=util-linux-build /out /opt/rainbond-util-linux-fixed
COPY build/util-linux-security/artifact.py build/util-linux-security/baseline-components.json /tmp/util-linux-security/
RUN python /tmp/util-linux-security/artifact.py install /opt/rainbond-util-linux-fixed /tmp/util-linux-security/baseline-components.json && \
    rm -rf /opt/rainbond-util-linux-fixed /tmp/util-linux-security

COPY --from=ncurses-build /out /opt/rainbond-infocmp-fixed
COPY build/ncurses-security/artifact.py build/ncurses-security/source-lock.json /tmp/ncurses-security/
RUN python /tmp/ncurses-security/artifact.py install /opt/rainbond-infocmp-fixed && \
    rm -rf /opt/rainbond-infocmp-fixed /tmp/ncurses-security

ARG VERSION
ARG RAINBOND_ERROR_REPORTING_DSN=
ARG RAINBOND_ERROR_REPORTING_CONSOLE_DSN=
ARG RAINBOND_ERROR_REPORTING_BACKEND_DSN=
ARG RAINBOND_ERROR_REPORTING_FRONTEND_TUNNEL=/console/sentry
ARG RAINBOND_SENTRY_PROXY_TARGET=https://sentry.goodrain.com
ARG RAINBOND_POSTHOG_API_HOST=/console/posthog
ARG RAINBOND_POSTHOG_UI_HOST=https://posthog.goodrain.com
ARG RAINBOND_POSTHOG_PROXY_TARGET=https://posthog.goodrain.com
ARG RAINBOND_POSTHOG_ASSET_PROXY_TARGET=https://posthog.goodrain.com

# Copy dependencies before application files so code/UI/version updates keep
# the large dependency blob unchanged in both registries.
COPY --from=helm-build /helm /usr/local/bin/helm
COPY --from=dependencies /app/ui/py_venv /app/ui/py_venv
COPY --from=build-console /tmp/runtime-static/source /app/ui/www/static
COPY --from=build-console /tmp/runtime-static/collected /app/ui/static
COPY --from=build-console /app/ui /app/ui
COPY --from=promql-build /out/promql-parser /app/ui/bin/linux/promql-parser
COPY --from=promql-build /out/promql-parser-arm64 /app/ui/bin/linux/promql-parser-arm64

# Validate all final physical ACL consumers before replacing the three reviewed artifacts.
COPY --from=acl-build /out /opt/rainbond-acl-fixed
COPY build/acl-security/install_fixed.py build/acl-security/elf_identity.py build/acl-security/source-lock.json build/acl-security/runtime-policy.json build/acl-security/check_normal.py /tmp/acl-security/
RUN python /tmp/acl-security/install_fixed.py /opt/rainbond-acl-fixed && \
    python /tmp/acl-security/check_normal.py && \
    rm -rf /opt/rainbond-acl-fixed /tmp/acl-security
WORKDIR /app/ui

ENV PATH=/app/ui/py_venv/bin:$PATH
# Fail the native image build if trimming redundant system imaging/client helpers breaks real imports.
RUN python -c "import ssl, sqlite3, _cffi_backend; import MySQLdb._mysql; from PIL import _imaging, _imagingft, _imagingcms, _webp; from geventwebsocket.gunicorn.workers import GeventWebSocketWorker; ssl.create_default_context()" && \
    command -v mysql && command -v sqlite3
ENV PORT 7070
ENV IS_OPEN_API=true
ENV RELEASE_DESC=${RELEASE_DESC}
ENV HOME_DIR=/app
ENV RAINBOND_ERROR_REPORTING_DSN=${RAINBOND_ERROR_REPORTING_DSN}
ENV RAINBOND_ERROR_REPORTING_FRONTEND_DSN=https://dec2adb7a6a5451ca440dc1c7c9d583a@sentry.goodrain.com/2
ENV RAINBOND_ERROR_REPORTING_CONSOLE_DSN=${RAINBOND_ERROR_REPORTING_CONSOLE_DSN}
ENV RAINBOND_ERROR_REPORTING_BACKEND_DSN=${RAINBOND_ERROR_REPORTING_BACKEND_DSN}
ENV RAINBOND_ERROR_REPORTING_FRONTEND_TUNNEL=${RAINBOND_ERROR_REPORTING_FRONTEND_TUNNEL}
ENV RAINBOND_SENTRY_PROXY_TARGET=${RAINBOND_SENTRY_PROXY_TARGET}
ENV RAINBOND_POSTHOG_API_HOST=${RAINBOND_POSTHOG_API_HOST}
ENV RAINBOND_POSTHOG_UI_HOST=${RAINBOND_POSTHOG_UI_HOST}
ENV RAINBOND_POSTHOG_PROXY_TARGET=${RAINBOND_POSTHOG_PROXY_TARGET}
ENV RAINBOND_POSTHOG_ASSET_PROXY_TARGET=${RAINBOND_POSTHOG_ASSET_PROXY_TARGET}

VOLUME /app/data
VOLUME /app/logs

EXPOSE 7070

CMD [ "bash", "/app/ui/entrypoint.sh" ]
