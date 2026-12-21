set -e
mkdir -p /var/log/myapp
echo "current log line" > /var/log/myapp/app.log
for i in 1 2 3 4 5; do head -c 20M /dev/zero > /var/log/myapp/app.log.$i; done
