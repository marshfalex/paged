set -e
chmod +x /opt/backup.sh
( crontab -l 2>/dev/null | { grep -v backup.sh || true; }; echo '30 2 * * * /opt/backup.sh' ) | crontab -
service cron start
