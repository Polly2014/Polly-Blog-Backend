from pydantic_settings import BaseSettings
from typing import List, Optional
from pathlib import Path

# 项目根目录
BASE_DIR = Path(__file__).resolve().parent

class Settings(BaseSettings):
    # API 配置
    api_key: str = ""
    deepseek_api_key: str = ""
    deepseek_api_timeout: int = 60  # API 超时时间（秒）
    deepseek_max_retries: int = 3   # 最大重试次数
    
    # 应用配置
    debug: bool = False
    port: int = 50206
    host: str = "0.0.0.0"
    environment: str = "development"
    
    # SSL 证书路径 (可通过环境变量覆盖)
    ssl_certfile: str = str(BASE_DIR / "certs" / "fullchain.pem")
    ssl_keyfile: str = str(BASE_DIR / "certs" / "privkey.pem")
    use_https: bool = True
    
    # 安全配置
    allowed_origins: List[str] = [
        "https://polly2014.github.io",
        "https://polly.wang",
        "https://*.polly.wang",
        "http://localhost:1111",
        "http://127.0.0.1:1111",
        "https://localhost:*",
        "https://127.0.0.1:*"
    ]
    
    # 资源配置
    profile_url: str = "https://your-azure-storage.blob.core.windows.net/config/profile_polly.json"
    local_profile_path: str = "profile_polly.json"  # 添加本地配置文件路径
    
    class Config:
        env_file = ".env"
        case_sensitive = False

settings = Settings()