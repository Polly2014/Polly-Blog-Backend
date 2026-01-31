#!/bin/bash

# 检查 FastAPI 服务状态
service_status=$(systemctl is-active fastapi)

if [ "$service_status" != "active" ]; then
    echo "$(date): FastAPI 服务不活跃，正在尝试重启..." >> /home/azureuser/FastAPI_Server/monitor.log
    systemctl restart fastapi
    echo "$(date): 重启命令已执行" >> /home/azureuser/FastAPI_Server/monitor.log
else
    echo "$(date): FastAPI 服务运行正常" >> /home/azureuser/FastAPI_Server/monitor.log
fi
