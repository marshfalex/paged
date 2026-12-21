grep -q "current log line" /var/log/myapp/app.log && ! ls /var/log/myapp/app.log.* >/dev/null 2>&1
