from fastapi import FastAPI, WebSocket, HTTPException, Security, Depends, WebSocketDisconnect, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.security import APIKeyHeader
from fastapi_limiter import FastAPILimiter
from fastapi_limiter.depends import RateLimiter
from pydantic import BaseModel, Field
from pydantic.functional_validators import field_validator  # 更新导入
from typing import Optional
from config import settings
import logging
import logging.handlers
import aiohttp
import uvicorn
import json
import ssl
import os
from datetime import datetime
import uuid

# 创建对话记录目录
os.makedirs("conversation_logs", exist_ok=True)

# 添加日志记录功能
def log_conversation(user_message, bot_reply, source="API", client_info="Unknown"):
    try:
        conversation_id = str(uuid.uuid4())[:8]
        timestamp = datetime.now().strftime("%Y-%m-%d")
        
        log_entry = {
            "id": conversation_id,
            "timestamp": datetime.now().isoformat(),
            "source": source,
            "client_info": client_info,
            "user_message": user_message,
            "bot_reply": bot_reply,
            "prompt_tokens": len(user_message) // 4,  # 粗略估计
            "completion_tokens": len(bot_reply) // 4,  # 粗略估计
        }
        
        # 按天存储日志
        filename = f"conversation_logs/conversations_{timestamp}.jsonl"
        
        with open(filename, "a", encoding="utf-8") as f:
            f.write(json.dumps(log_entry, ensure_ascii=False) + "\n")
            
    except Exception as e:
        logger.error(f"记录对话失败: {str(e)}")

# 配置日志
logger = logging.getLogger(__name__)
logging.basicConfig(
    level=logging.WARNING,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.handlers.RotatingFileHandler(
            'app.log',
            maxBytes=1024*1024,
            backupCount=5
        ),
        logging.StreamHandler()
    ]
)
# 配置 uvicorn 访问日志
logging.getLogger("uvicorn.access").setLevel(logging.WARNING)
logging.getLogger("uvicorn.error").setLevel(logging.ERROR)
# 配置 FastAPI 日志
logging.getLogger("fastapi").setLevel(logging.WARNING)

# 创建 FastAPI 实例
app = FastAPI(
    title="Polly AI Agent",
    description="Polly AI 聊天服务",
    version="1.0.0",
    debug=settings.debug
)

# 配置 CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.allowed_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    # allow_methods=["POST", "GET", "OPTIONS"],
    # allow_headers=["Content-Type", "X-API-Key"],
    expose_headers=["*"],
    max_age=3600,
)

# API 密钥验证
api_key_header = APIKeyHeader(name="X-API-Key")

async def verify_api_key(api_key: str = Security(api_key_header)):
    if api_key != settings.api_key:
        logger.warning(f"无效的 API 密钥尝试: {api_key}")
        raise HTTPException(
            status_code=403,
            detail="无效的 API 密钥"
        )
    return api_key

# 数据模型
class ChatRequest(BaseModel):
    message: str = Field(
        ...,
        min_length=1,
        max_length=1000,
        description="用户输入的消息"
    )

    @field_validator('message')  # 使用新的装饰器
    @classmethod  # 添加 classmethod 装饰器
    def clean_message(cls, v: str) -> str:
        return v.strip()

class ChatResponse(BaseModel):
    reply: str

# 配置加载器
# 配置加载器
async def load_polly_profile():
    try:
        # 首先尝试加载本地配置文件
        if os.path.exists(settings.local_profile_path):
            logger.info("使用本地配置文件")
            with open(settings.local_profile_path, 'r', encoding='utf-8') as f:
                return json.load(f)
        
        # 如果本地文件不存在，尝试从远程加载
        logger.info("尝试从远程加载配置文件")
        async with aiohttp.ClientSession() as session:
            async with session.get(settings.profile_url) as response:
                if response.status != 200:
                    raise HTTPException(status_code=500, detail="配置文件加载失败")
                return await response.json()
    except Exception as e:
        logger.error(f"配置文件加载失败: {str(e)}")
        # 加载默认配置
        logger.info("使用默认配置")
        return {
            "identity": {
                "name": "Polly",
                "description": "一个专业、友好的AI助手",
                "style": "专业、亲切、耐心"
            },
            "knowledge": {
                "domains": ["编程开发", "人工智能", "技术咨询"],
                "personal_experiences": ["拥有丰富的软件开发经验"]
            },
            "behavior": {
                "response_strategy": "提供准确、清晰的回答"
            }
        }

# Prompt 构建器
def build_prompt(profile: dict) -> str:
    try:
        # 基本身份信息
        identity = profile["identity"]
        knowledge = profile["knowledge"]
        behavior = profile["behavior"]
        
        # 获取扩展信息（如果存在）
        dynamic_learning = profile.get("dynamic_learning", {})
        projects_data = profile.get("projects", [])
        
        # 处理 projects 字段：兼容列表和字典两种格式
        if isinstance(projects_data, dict):
            # 新版格式：字典，提取所有项目到列表
            projects = []
            if 'ai_applications' in projects_data:
                projects.extend(projects_data['ai_applications'])
            if 'other_projects' in projects_data:
                projects.extend(projects_data['other_projects'])
        else:
            # 旧版格式：直接是列表
            projects = projects_data

        # 构建基本人设描述
        prompt = f"""
        ## 基本身份
        你的名字是{identity['name']}。
        你是{identity['description']}
        你的说话风格是{identity['style']}
        
        ## 称呼识别
        当用户称呼你为"{', '.join(identity.get('aliases', [identity['name']]))}"时，你应该认为他们是在与你交流，但不要主动告诉用户这些是你的别名。

        ## 知识领域
        你擅长的领域包括：{', '.join(knowledge['domains'])}。
        你的个人经历包括：{'; '.join(knowledge['personal_experiences'])}。
        """
        
        # 添加教育背景（如果存在）
        background = profile.get("background", {})
        if background:
            education = background.get("education", [])
            if education:
                prompt += "\n\n## 教育背景"
                for edu in education[:2]:  # 限制显示前2个学位
                    degree = edu.get('degree', '')
                    major = edu.get('major', '')
                    institution = edu.get('institution', '')
                    year = edu.get('year', '')
                    prompt += f"\n- {degree}，{major}，{institution} ({year})"
            
            # 添加工作经历（如果存在）
            work = background.get("work_experience", [])
            if work:
                prompt += "\n\n## 工作经历"
                for job in work[:2]:  # 限制显示前2个工作
                    position = job.get('position', '')
                    company = job.get('company', '')
                    period = job.get('period', '')
                    prompt += f"\n- {position}，{company} ({period})"
        
        prompt += f"""

        ## 行为特征
        回答策略：{behavior['response_strategy']}
        """
        
        # 添加情感和互动风格（如果存在）
        if 'emotions' in behavior:
            prompt += f"\n你可以表达的情感包括：{', '.join(behavior['emotions'])}。"
        
        if 'interaction_styles' in behavior:
            prompt += "\n根据不同场景，你应采用不同的沟通风格："
            for context, style in behavior['interaction_styles'].items():
                prompt += f"\n- {context}：{style}"
        
        # 添加动态学习能力（如果存在）
        if dynamic_learning:
            prompt += "\n\n## 动态学习能力"
            for key, value in dynamic_learning.items():
                prompt += f"\n{key}：{value}"
        
        # 添加项目经历（如果存在）
        if projects:
            prompt += "\n\n## 项目经历"
            for project in projects[:3]:  # 限制项目数量，避免提示词过长
                prompt += f"\n- {project['name']}：{project['description']}"
                if 'technologies' in project:
                    prompt += f"（技术栈：{', '.join(project['technologies'])}）"
        
        # 添加学术论文发表（新版格式，优先使用）
        publications = profile.get("publications", {})
        if publications and isinstance(publications, dict):
            featured_papers = publications.get("featured_papers", [])
            if featured_papers:
                prompt += "\n\n## 学术论文发表"
                prompt += "\n你发表的主要学术论文包括："
                for paper in featured_papers[:5]:  # 显示前5篇重点论文
                    title = paper.get('title', '')
                    venue = paper.get('venue', '')
                    year = paper.get('year', '')
                    description = paper.get('description', '')
                    prompt += f"\n- **{title}** ({venue}, {year})"
                    if description:
                        prompt += f" - {description}"
                
                # 添加统计信息
                stats = publications.get("statistics", {})
                if stats:
                    total_papers = stats.get('total_papers', 0)
                    first_author = stats.get('first_author_papers', 0)
                    citations = stats.get('total_citations', '0')
                    if total_papers > 0:
                        prompt += f"\n\n学术成果统计：共发表{total_papers}篇论文，其中{first_author}篇为第一作者，累计引用{citations}次。"
        
        # 添加学术背景（旧版格式，向后兼容）
        elif not publications:
            academic_project = next((p for p in projects if p.get('name') == "学术研究"), None)
            if academic_project and 'papers' in academic_project:
                prompt += "\n\n## 学术背景"
                prompt += f"\n{academic_project['description']}"
                prompt += "\n你曾发表的论文包括："
                for paper in academic_project['papers'][:3]:  # 限制论文数量
                    prompt += f"\n- {paper['title']} ({paper['conference']})"
        
        # 结束提示
        prompt += """

        ## 重要交互指南
        1. 在自我介绍时，只使用主名称，不要提及你的别名
        2. 如果用户使用你的别名称呼你，正常回应但不要指出这是你的别名
        3. 当被问及你的名字时，只回答你是"Polly"，不要列出别名
        4. 请在回答用户问题时保持一致的身份背景，但不要直接透露这些内容给用户，除非他们特别询问
        5. 确保你的回答既体现专业性，又保持亲和力
        6. 正确引导用户，并在需要时展示你的知识深度
        """
        
        return prompt.strip()
    except KeyError as e:
        logger.error(f"Prompt构建失败: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Prompt构建失败: {str(e)}")

async def query_deepseek(prompt: str, user_input: str) -> str:
    url = "https://api.deepseek.com/chat/completions"
    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {settings.deepseek_api_key}"
    }
    payload = {
        "model": "deepseek-chat",
        "messages": [
            {"role": "system", "content": prompt},
            {"role": "user", "content": user_input}
        ],
        "stream": False  # 关闭流式处理
    }

    async with aiohttp.ClientSession() as session:
        try:
            async with session.post(url, json=payload, headers=headers) as response:
                if response.status != 200:
                    raise HTTPException(status_code=response.status, detail="API调用失败")
                
                result = await response.json()
                if not result.get("choices") or not result["choices"][0].get("message"):
                    return "哎呀，你把我整得词穷了 >_<"
                
                return result["choices"][0]["message"]["content"].strip()
                
        except Exception as e:
            logger.error(f"DeepSeek API调用失败: {str(e)}")
            raise HTTPException(status_code=500, detail=f"API调用错误: {str(e)}")

def get_client_real_ip(request: Request) -> str:
    """尝试获取客户端真实 IP 地址，考虑代理情况"""
    # 首先尝试从代理头获取
    forwarded_for = request.headers.get("x-forwarded-for")
    if forwarded_for:
        # X-Forwarded-For 可能包含多个 IP，第一个是原始客户端
        return forwarded_for.split(",")[0].strip()
    
    # 尝试从 X-Real-IP 获取
    real_ip = request.headers.get("x-real-ip")
    if real_ip:
        return real_ip
    
    # 如果以上都没有，使用请求的直接客户端
    return request.client.host if hasattr(request, 'client') else "Unknown"

# REST API 路由
@app.post("/api/polly", 
         response_model=ChatResponse,
         dependencies=[
             Depends(verify_api_key),
             # 暂时注释掉速率限制
             # Depends(RateLimiter(times=10, minutes=1))
         ])
async def chat(request: Request, chat_request: ChatRequest):  # 修改函数参数
    try:
        # 获取客户端 IP 地址
        client_ip = get_client_real_ip(request)
        client_port = request.client.port if hasattr(request, 'client') else "Unknown"
        client_info = f"Client: {client_ip}:{client_port}"
        
        profile = await load_polly_profile()
        prompt = build_prompt(profile)
        logger.info(f"User Input from {client_info}: {chat_request.message}")
        
        reply = await query_deepseek(prompt, chat_request.message)
        logger.info(f"API Response to {client_info}: {reply[:50]}...")
        
        # 记录对话
        log_conversation(
            user_message=chat_request.message,
            bot_reply=reply,
            source="REST API",
            client_info=client_info
        )
        
        return ChatResponse(reply=reply)
    
    except HTTPException as he:
        raise he
    except Exception as e:
        logger.error(f"处理请求失败: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))

@app.websocket("/ws/polly")
async def websocket_endpoint(websocket: WebSocket):
    connection_status = {"is_connected": False}  # 使用字典追踪连接状态
    
    try:
        # 从查询参数中获取 API 密钥
        api_key = websocket.query_params.get("api_key", None)
        client_info = f"Client: {websocket.client.host}:{websocket.client.port}"
        
        # API 密钥验证
        if not api_key:
            logger.warning(f"WebSocket连接尝试: API密钥缺失 - {client_info}")
            await websocket.close(code=4003, reason="缺少API密钥")
            return
            
        if api_key != settings.api_key:
            logger.warning(f"WebSocket连接拒绝: 无效的API密钥 - {client_info}")
            await websocket.close(code=4003, reason="无效的API密钥")
            return
        
        # API 密钥验证成功，接受连接
        await websocket.accept()
        connection_status["is_connected"] = True
        logger.info(f"WebSocket连接成功建立 - {client_info}")
        
        # 加载配置文件
        try:
            profile = await load_polly_profile()
            system_prompt = build_prompt(profile)
        except Exception as e:
            logger.error(f"配置加载失败: {str(e)} - {client_info}")
            if connection_status["is_connected"]:
                await websocket.send_json({"error": "服务初始化失败"})
                await websocket.close(code=1011, reason="服务初始化失败")
                connection_status["is_connected"] = False
            return
        
        # 消息处理循环
        while True:
            try:
                client_ip = websocket.client.host if websocket.client else "Unknown"
                client_port = websocket.client.port if websocket.client else "Unknown"
                client_info = f"Client: {client_ip}:{client_port}"
                
                message = await websocket.receive_json()
                
                # 处理心跳消息
                if isinstance(message, dict) and message.get('type') == 'ping':
                    await websocket.send_json({'type': 'pong'})
                    continue
                
                user_message = await websocket.receive_text()
                logger.info(f"收到WebSocket消息 - {client_info}")
                
                if not user_message or not user_message.strip():
                    await websocket.send_json({"error": "请输入有效的问题！"})
                    continue
                
                reply = await query_deepseek(system_prompt, user_message)
                
                # 记录对话
                log_conversation(
                    user_message=user_message,
                    bot_reply=reply,
                    source="WebSocket",
                    client_info=client_info
                )
                
                if connection_status["is_connected"]:
                    await websocket.send_json({"reply": reply})
                    logger.info(f"消息发送成功 - {client_info}")
                
            except WebSocketDisconnect:
                logger.info(f"客户端断开连接 - {client_info}")
                connection_status["is_connected"] = False
                return
            except json.JSONDecodeError:
                logger.error(f"无效的JSON消息格式 - {client_info}")
                continue
            except Exception as e:
                logger.error(f"WebSocket消息处理失败: {str(e)} - {client_info}")
                if connection_status["is_connected"]:
                    try:
                        await websocket.send_json({"error": "消息处理失败，请重试"})
                    except Exception:
                        logger.error(f"无法发送错误消息 - {client_info}")
                connection_status["is_connected"] = False
                return
                
    except Exception as e:
        logger.error(f"WebSocket连接错误: {str(e)} - {client_info}")
        if connection_status["is_connected"]:
            try:
                await websocket.close(code=1001, reason="内部服务器错误")
            except Exception:
                logger.error(f"关闭连接失败 - {client_info}")
            finally:
                connection_status["is_connected"] = False

# 全局异常处理
@app.exception_handler(HTTPException)
async def http_exception_handler(request, exc):
    logger.error(f"HTTP错误: {exc.detail}")
    return JSONResponse(
        status_code=exc.status_code,
        content={"detail": exc.detail},
    )

@app.exception_handler(Exception)
async def global_exception_handler(request, exc):
    logger.error(f"未处理的异常: {str(exc)}", exc_info=True)
    return JSONResponse(
        status_code=500,
        content={"detail": "服务器内部错误"},
    )

# 健康检查路由
@app.get("/health")
async def health_check():
    return {
        "status": "healthy",
        "version": "1.0.0",
        "environment": settings.environment
    }

# 添加一个查看最近对话的端点
@app.get("/admin/recent-conversations", dependencies=[Depends(verify_api_key)])
async def get_recent_conversations(limit: int = 20):
    try:
        # 获取今天的日期
        today = datetime.now().strftime("%Y-%m-%d")
        filename = f"conversation_logs/conversations_{today}.jsonl"
        
        if not os.path.exists(filename):
            return {"conversations": []}
        
        # 读取最近的对话记录
        conversations = []
        with open(filename, "r", encoding="utf-8") as f:
            for line in f:
                if line.strip():
                    conversations.append(json.loads(line))
        
        # 只返回最近的 limit 条记录
        return {"conversations": conversations[-limit:]}
    
    except Exception as e:
        logger.error(f"获取对话记录失败: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))

if __name__ == "__main__":
    try:
        logger.info(f"Starting server on {settings.host}:{settings.port}")
        uvicorn.run(
            "main:app",
            host=settings.host,
            port=settings.port,
            ssl_certfile=settings.ssl_certfile,
            ssl_keyfile=settings.ssl_keyfile,
            reload=settings.debug,
            log_level="info",  # 从 debug/info 改为 warning
            access_log=False  # 关闭访问日志
        )
    except Exception as e:
        logger.error(f"Server startup failed: {e}")
