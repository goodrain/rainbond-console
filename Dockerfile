FROM registry.cn-hangzhou.aliyuncs.com/goodrain/rainbond:v6.10.4-vm-full-20261201-59c6ece@sha256:7ac9ee324423a025c244e39961b45349ce6cea8f16a5d3b8ff4402e23e9f78d4
# Keep the deployed VM release; apply only the verified cleanup projection.
RUN echo '9e5ba5b600777ec329dc6d4d822851cb59ab7a7c72197c74b09bd1c98379f3a7  /app/ui/console/services/cleanup_inventory.py' | sha256sum -c -
COPY console/services/cleanup_inventory.py /app/ui/console/services/cleanup_inventory.py
RUN python -m py_compile /app/ui/console/services/cleanup_inventory.py
LABEL io.rainbond.cleanup.source="0a3ccd885fce75c99ad7009b609cd78055a8fdb7"
