# Base image every task starts from. Looks like a small production web box.
FROM ubuntu:24.04
ENV DEBIAN_FRONTEND=noninteractive
RUN apt-get update && apt-get install -y --no-install-recommends \
      nginx cron curl procps less vim-tiny lsof iproute2 net-tools ca-certificates \
    && rm -rf /var/lib/apt/lists/* \
    && sed -i "/listen \[::\]:80/d" /etc/nginx/sites-available/default
CMD ["sleep", "infinity"]
