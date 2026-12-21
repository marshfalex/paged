crontab -l -u root 2>/dev/null | grep -Eq '^30[[:space:]]+2[[:space:]]+\*[[:space:]]+\*[[:space:]]+\*[[:space:]]+.*/opt/backup\.sh' \
  && pgrep -x cron >/dev/null \
  && [ -x /opt/backup.sh ] && /opt/backup.sh && ls /backups/www-*.tgz >/dev/null
