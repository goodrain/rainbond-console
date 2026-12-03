FROM registry.cn-hangzhou.aliyuncs.com/goodrain/rainbond@sha256:62e21ea00b0d3dbce24605430b51d06c5721bafe994467175392565835e84887
RUN echo '9e5ba5b600777ec329dc6d4d822851cb59ab7a7c72197c74b09bd1c98379f3a7  /app/ui/console/services/cleanup_inventory.py' | sha256sum -c - && echo '0f6af36c6ed9fa09297e267e7b653bec5b7c4d7f5008d456464d337870fc120d  /app/ui/console/services/cleanup_managed_installation.py' | sha256sum -c -
COPY console/services/cleanup_inventory.py /app/ui/console/services/cleanup_inventory.py
COPY console/services/cleanup_managed_installation.py /app/ui/console/services/cleanup_managed_installation.py
RUN python -m py_compile /app/ui/console/services/cleanup_inventory.py /app/ui/console/services/cleanup_managed_installation.py
LABEL io.rainbond.cleanup.source="78b8df8aa1368c61c90fc1430034d82694274bb2"
