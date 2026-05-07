"""OpenAI 兼容 Provider 基类"""

import time
from typing import Optional
import httpx

from novel_agent.models.provider import BaseProvider, ChatResponse, ChatMessage, TokenUsage
from novel_agent.logs.logger import get_logger, CallLog


class OpenAICompatibleProvider(BaseProvider):
    """OpenAI 兼容 API Provider 基类"""
    
    name: str = "openai-compatible"
    
    def __init__(
        self,
        api_key: str,
        base_url: str,
        name: str = "custom",
        default_model: Optional[str] = None,
        timeout: float = 120.0,
        models: Optional[list[str]] = None,
    ):
        """
        初始化 Provider
        
        Args:
            api_key: API Key
            base_url: API Base URL (如 https://api.openai.com/v1)
            name: Provider 名称
            default_model: 默认模型
            timeout: 请求超时时间 (秒)
            models: 可用模型列表
        """
        self.api_key = api_key
        self.base_url = base_url.rstrip("/")
        self.name = name
        self.default_model = default_model
        self.timeout = timeout
        self.models: list[str] = models or []

        # HTTP 客户端
        self._client: Optional[httpx.Client] = None
    
    def _get_client(self) -> httpx.Client:
        """获取 HTTP 客户端"""
        if self._client is None:
            self._client = httpx.Client(
                base_url=self.base_url,
                headers={
                    "Authorization": f"Bearer {self.api_key}",
                    "Content-Type": "application/json",
                },
                timeout=self.timeout,
            )
        return self._client
    
    def chat(
        self,
        messages: list[ChatMessage],
        model: Optional[str] = None,
        temperature: float = 0.7,
        max_tokens: Optional[int] = None,
        **kwargs,
    ) -> ChatResponse:
        """发送对话请求"""
        start_time = time.time()
        
        model = model or self.default_model or "gpt-3.5-turbo"
        
        # 构建请求
        request_data = {
            "model": model,
            "messages": [{"role": m.role, "content": m.content} for m in messages],
            "temperature": temperature,
        }
        
        if max_tokens:
            request_data["max_tokens"] = max_tokens
        
        # 添加其他参数
        for key, value in kwargs.items():
            if key not in ("model", "messages", "temperature", "max_tokens"):
                request_data[key] = value
        
        # 记录原始请求
        raw_request = {
            "url": f"{self.base_url}/chat/completions",
            "headers": {"Authorization": f"Bearer {self.api_key[:8]}..."},
            "body": request_data,
        }
        
        try:
            client = self._get_client()
            response = client.post("/chat/completions", json=request_data)
            response.raise_for_status()
            
            result = response.json()
            
            # 提取响应内容
            content = ""
            usage = TokenUsage()
            
            if "choices" in result and len(result["choices"]) > 0:
                choice = result["choices"][0]
                if "message" in choice:
                    content = choice["message"].get("content", "")
            
            if "usage" in result:
                usage = TokenUsage(
                    prompt_tokens=result["usage"].get("prompt_tokens", 0),
                    completion_tokens=result["usage"].get("completion_tokens", 0),
                    total_tokens=result["usage"].get("total_tokens", 0),
                )
            
            latency_ms = int((time.time() - start_time) * 1000)
            
            chat_response = ChatResponse(
                content=content,
                model=model,
                provider=self.name,
                usage=usage,
                raw_response=result,
                latency_ms=latency_ms,
            )
            
            # 记录日志
            call_log = CallLog.from_response(
                provider=self.name,
                model=model,
                request=raw_request,
                response=chat_response,
                latency_ms=latency_ms,
            )
            get_logger().log(call_log)
            
            return chat_response
            
        except httpx.HTTPStatusError as e:
            latency_ms = int((time.time() - start_time) * 1000)
            error_msg = f"HTTP Error: {e.response.status_code} - {e.response.text[:500]}"
            
            chat_response = ChatResponse(
                content="",
                model=model,
                provider=self.name,
                latency_ms=latency_ms,
                error=error_msg,
            )
            
            # 记录错误日志
            call_log = CallLog.from_response(
                provider=self.name,
                model=model,
                request=raw_request,
                response=chat_response,
                latency_ms=latency_ms,
            )
            get_logger().log(call_log)
            
            return chat_response
            
        except Exception as e:
            latency_ms = int((time.time() - start_time) * 1000)
            error_msg = f"Error: {str(e)}"
            
            chat_response = ChatResponse(
                content="",
                model=model,
                provider=self.name,
                latency_ms=latency_ms,
                error=error_msg,
            )
            
            # 记录错误日志
            call_log = CallLog.from_response(
                provider=self.name,
                model=model,
                request=raw_request,
                response=chat_response,
                latency_ms=latency_ms,
            )
            get_logger().log(call_log)
            
            return chat_response
    
    def list_models(self) -> list[str]:
        """
        列出可用模型
        
        策略:
        1. 如果配置了 models 列表，直接返回
        2. 否则尝试调用 /models 端点
        3. 如果都失败，返回空列表
        """
        # 优先使用配置的模型列表
        if self.models:
            return list(self.models)
        
        try:
            client = self._get_client()
            response = client.get("/models")
            response.raise_for_status()
            
            result = response.json()
            models = []
            
            if "data" in result:
                for item in result["data"]:
                    if "id" in item:
                        models.append(item["id"])
            
            return models
        except httpx.HTTPStatusError as e:
            # HTTP 错误，API 可能不支持 /models 端点
            return []
        except Exception:
            # 其他错误
            return []
    
    def estimate_tokens(self, text: str) -> int:
        """估算 token 数量 (粗略估算：中文约 2 字符/token，英文约 4 字符/token)"""
        # 简单估算：按字符数 / 4
        return len(text) // 4
    
    def close(self):
        """关闭客户端"""
        if self._client:
            self._client.close()
            self._client = None


# 别名
OpenAIProvider = OpenAICompatibleProvider
