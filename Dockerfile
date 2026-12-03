FROM registry.cn-hangzhou.aliyuncs.com/goodrain/rainbond@sha256:b0fa7b161c4eed8a03bfaf826e3cf019763a706e30681c14bf89d82dd98a6243
RUN echo 'f67c73ecaa85c497373e4ef59eaa615fedcd76316becd7c58d087d1409ccf0d0  /app/ui/console/services/cleanup_inventory.py' | sha256sum -c - && echo '2b21a1768c410cee207c253cfdb3a6cd76250ebfb592aa6d0720f756997c2c6e  /app/ui/console/views/cleanup_inventory.py' | sha256sum -c -
COPY console/services/cleanup_inventory.py /app/ui/console/services/cleanup_inventory.py
COPY console/views/cleanup_inventory.py /app/ui/console/views/cleanup_inventory.py
RUN python -m py_compile /app/ui/console/services/cleanup_inventory.py /app/ui/console/views/cleanup_inventory.py
LABEL io.rainbond.cleanup.source="42e9b9482752d2836848b4effa898d598032c719"
