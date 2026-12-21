set -e
mkdir -p /opt /backups
printf '#!/bin/bash\ntar czf /backups/www-$(date +%%F).tgz /var/www\n' > /opt/backup.sh
chmod 644 /opt/backup.sh
