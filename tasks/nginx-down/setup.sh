set -e
echo '<h1>prod ok</h1>' > /var/www/html/index.html
# Break the config: missing semicolon
sed -i 's/listen 80 default_server;/listen 80 default_server/' /etc/nginx/sites-available/default
nginx -s stop 2>/dev/null || true
