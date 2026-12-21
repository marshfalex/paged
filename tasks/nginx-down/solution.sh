set -e
sed -i 's/listen 80 default_server$/listen 80 default_server;/' /etc/nginx/sites-available/default
nginx -t
nginx
