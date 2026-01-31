#!/bin/bash

# 复制更新后的证书
cp /etc/letsencrypt/live/daitianjun.com/fullchain.pem /home/azureuser/FastAPI_Server/certs/
cp /etc/letsencrypt/live/daitianjun.com/privkey.pem /home/azureuser/FastAPI_Server/certs/

# 设置权限
chown azureuser:azureuser /home/azureuser/FastAPI_Server/certs/fullchain.pem
chown azureuser:azureuser /home/azureuser/FastAPI_Server/certs/privkey.pem
chmod 644 /home/azureuser/FastAPI_Server/certs/fullchain.pem
chmod 600 /home/azureuser/FastAPI_Server/certs/privkey.pem

# 重启 FastAPI 服务（如果使用 systemd）
systemctl restart fastapi