# Raspberry Pi OS (64-bit) userland for the Nuggies display emulator.
#
# Raspberry Pi OS 64-bit is Debian arm64 plus the archive.raspberrypi.com
# repository. Apple Silicon runs arm64 natively, so this is the same userland
# and package set the Pi gets, with no QEMU. Pi kernel, firmware and /dev/gpio*
# are not here; the emulator shims stand in for the panel and GPIO.
#
# PIOS_SUITE must match the Pi (`cat /etc/os-release` there): trixie is the
# current Raspberry Pi OS, bookworm the one before it.
ARG PIOS_SUITE=trixie
FROM --platform=linux/arm64 debian:${PIOS_SUITE}
ARG PIOS_SUITE
# The keyring package Raspberry Pi OS itself installs (the old .gpg.key uses
# SHA1 bindings that trixie's apt rejects).
ARG RPI_KEYRING=2025.1+rpt1

ENV DEBIAN_FRONTEND=noninteractive LANG=C.UTF-8

# Raspberry Pi OS repository on top of Debian, as on a Pi.
RUN apt-get update \
 && apt-get install -y --no-install-recommends ca-certificates curl gnupg \
 && curl -fsSL -o /tmp/keyring.deb \
      "https://archive.raspberrypi.com/debian/pool/main/r/raspberrypi-archive-keyring/raspberrypi-archive-keyring_${RPI_KEYRING}_all.deb" \
 && dpkg -i /tmp/keyring.deb && rm /tmp/keyring.deb \
 && key=$(ls /usr/share/keyrings/raspberrypi-archive-keyring.* | head -1) \
 && printf 'Types: deb\nURIs: http://archive.raspberrypi.com/debian/\nSuites: %s\nComponents: main\nSigned-By: %s\n' \
      "${PIOS_SUITE}" "$key" > /etc/apt/sources.list.d/raspi.sources \
 && printf 'PRETTY_NAME="Raspberry Pi OS (emulator, %s)"\n' "${PIOS_SUITE}" > /etc/rpi-issue \
 && rm -rf /var/lib/apt/lists/*

# System packages: the list in setup.sh install_system_packages, minus the
# network daemons a container cannot run, plus build tools for rgbmatrix.
RUN apt-get update && apt-get upgrade -y \
 && apt-get install -y --no-install-recommends \
      python3-pip python3-pil python3-dev \
      python3-protobuf python3-pandas python3-requests \
      git curl screen procps tzdata fonts-dejavu-core \
      build-essential cmake ninja-build cython3 python3-venv \
 && rm -rf /var/lib/apt/lists/*

# Node.js 22, as setup.sh install_node.
RUN curl -fsSL https://deb.nodesource.com/setup_22.x | bash - \
 && apt-get install -y nodejs \
 && rm -rf /var/lib/apt/lists/*

# Python packages, as setup.sh (root, system interpreter).
COPY requirements-api.txt requirements-display.txt /tmp/req/
RUN pip install -r /tmp/req/requirements-api.txt --break-system-packages --ignore-installed --no-cache-dir \
 && pip install -r /tmp/req/requirements-display.txt --break-system-packages --ignore-installed --no-cache-dir

# rgbmatrix, built as setup.sh setup_rgbmatrix does. It compiles and imports
# here; at runtime the emulator shim on PYTHONPATH shadows it, because the
# real library needs the Pi's GPIO registers.
RUN git clone --depth 1 https://github.com/hzeller/rpi-rgb-led-matrix.git /var/tmp/rpi-rgb-led-matrix \
 && pip install /var/tmp/rpi-rgb-led-matrix --break-system-packages --ignore-installed --no-cache-dir \
 && python3 -c "import rgbmatrix, rgbmatrix.graphics; print('real rgbmatrix built:', rgbmatrix.__file__)"

# Website dependencies, kept in the image (and a named volume) so the Mac's
# own website/node_modules is never used or touched.
COPY website/package.json website/package-lock.json /app/website/
RUN cd /app/website && npm ci --no-audit --no-fund \
 && sha256sum package-lock.json > node_modules/.emulator-lock

RUN git config --system --add safe.directory /app

WORKDIR /app
ENV PYTHONPATH=/app/emulator/shim \
    PATH=/app/emulator/docker/bin:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin \
    NUGGIES_EMULATOR=1

EXPOSE 8000 8080 8090
ENTRYPOINT ["bash", "/app/emulator/docker/entrypoint.sh"]
