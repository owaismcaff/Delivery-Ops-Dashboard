#!/bin/bash
set -e

NGROK_AUTHTOKEN="YOUR_NGROK_AUTHTOKEN"
NGROK_DOMAIN="YOUR_STATIC_DOMAIN"       # e.g. something.ngrok-free.app
ADMIN_PASSWORD="CHANGE_ME"

echo "=== Installing Python, git, pip ==="
sudo apt-get update -y
sudo apt-get install -y python3-pip python3-venv git

echo "=== Cloning the app ==="
cd ~
git clone https://github.com/owaismcaff/Delivery-Ops-Dashboard.git app
cd app

echo "=== Setting up Python environment ==="
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt

echo "=== Creating data directory ==="
sudo mkdir -p /var/data
sudo chown ubuntu:ubuntu /var/data

echo "=== Generating a stable secret key ==="
SECRET_KEY=$(python3 -c "import secrets; print(secrets.token_hex(32))")

echo "=== Creating the app's systemd service ==="
sudo tee /etc/systemd/system/fasr-dashboard.service > /dev/null <<EOF
[Unit]
Description=Delivery Ops Dashboard
After=network.target

[Service]
User=ubuntu
WorkingDirectory=/home/ubuntu/app
Environment="FASR_DATA_DIR=/var/data"
Environment="FASR_ADMIN_PASSWORD=${ADMIN_PASSWORD}"
Environment="FASR_SECRET_KEY=${SECRET_KEY}"
ExecStart=/home/ubuntu/app/venv/bin/gunicorn webapp:app --bind 0.0.0.0:5000 --workers 1 --threads 4 --timeout 300
Restart=always

[Install]
WantedBy=multi-user.target
EOF

echo "=== Installing ngrok ==="
curl -sSL https://ngrok-agent.s3.amazonaws.com/ngrok.asc | sudo tee /etc/apt/trusted.gpg.d/ngrok.asc >/dev/null
echo "deb https://ngrok-agent.s3.amazonaws.com buster main" | sudo tee /etc/apt/sources.list.d/ngrok.list
sudo apt-get update -y
sudo apt-get install -y ngrok
ngrok config add-authtoken "${NGROK_AUTHTOKEN}"

echo "=== Creating the ngrok systemd service ==="
sudo tee /etc/systemd/system/fasr-ngrok.service > /dev/null <<EOF
[Unit]
Description=ngrok tunnel for Delivery Ops Dashboard
After=fasr-dashboard.service

[Service]
User=ubuntu
ExecStart=/usr/local/bin/ngrok http --url=${NGROK_DOMAIN} 5000
Restart=always

[Install]
WantedBy=multi-user.target
EOF

echo "=== Starting both services ==="
sudo systemctl daemon-reload
sudo systemctl enable fasr-dashboard fasr-ngrok
sudo systemctl start fasr-dashboard fasr-ngrok

echo ""
echo "=== DONE ==="
echo "Your dashboard should now be live at: https://${NGROK_DOMAIN}"
echo "Admin password is set to: ${ADMIN_PASSWORD}"
echo "Both services auto-restart on crash and on VM reboot."
echo "Check status with: sudo systemctl status fasr-dashboard fasr-ngrok"
