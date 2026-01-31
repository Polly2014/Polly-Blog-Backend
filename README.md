# Polly Blog Backend

Polly AI 聊天服务后端 - 为 [Polly's Blog](https://polly.wang) 提供 AI 助手 API 服务。

## 功能特性

- 🤖 基于 DeepSeek API 的 AI 聊天服务
- 🔐 API Key 认证
- 🌐 支持 REST API 和 WebSocket 两种接入方式
- 📝 对话日志记录
- 🔒 HTTPS 支持

## 技术栈

- **框架**: FastAPI
- **异步 HTTP**: aiohttp
- **配置管理**: pydantic-settings
- **LLM**: DeepSeek API

## 快速开始

### 1. 安装依赖

```bash
pip install -r requirements.txt
```

### 2. 配置环境变量

```bash
cp .env.example .env
# 编辑 .env 文件，填入你的 API 密钥
```

### 3. 启动服务

```bash
# 开发模式
python main.py

# 或使用 uvicorn
uvicorn main:app --host 0.0.0.0 --port 50206 --reload
```

## API 接口

### REST API

```bash
POST /api/polly
Content-Type: application/json
X-API-Key: your-api-key

{
  "message": "你好，请介绍一下自己"
}
```

### WebSocket

```javascript
const ws = new WebSocket('wss://your-domain:50206/ws/polly?api_key=your-api-key');
ws.send(JSON.stringify({ message: "你好" }));
```

### 健康检查

```bash
GET /health
```

## 部署

### Systemd 服务

创建 `/etc/systemd/system/polly-backend.service`:

```ini
[Unit]
Description=Polly Blog Backend
After=network.target

[Service]
Type=simple
User=azureuser
WorkingDirectory=/path/to/Polly-Blog-Backend
ExecStart=/usr/bin/python3 main.py
Restart=always
RestartSec=10

[Install]
WantedBy=multi-user.target
```

启用服务:

```bash
sudo systemctl enable polly-backend
sudo systemctl start polly-backend
```

## 项目结构

```
Polly-Blog-Backend/
├── main.py              # 主服务文件
├── config.py            # 配置管理
├── profile_polly.json   # AI 人设配置
├── requirements.txt     # Python 依赖
├── .env.example         # 环境变量示例
├── scripts/
│   ├── monitor.sh       # 服务监控脚本
│   └── copy_certs.sh    # SSL 证书更新脚本
└── README.md
```

## 与 Zola 前端联调

本项目设计为与 Zola 静态博客配合使用：

1. Zola 博客前端负责页面渲染
2. 本服务提供 AI 聊天 API
3. 前端通过 JavaScript 调用本服务 API

```
[Zola Blog] <---> [Polly Backend API] <---> [DeepSeek API]
```

## License

MIT
