"""Provider 基类定义"""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, Optional
import time


@dataclass
class TokenUsage:
    """Token 使用量"""
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0


@dataclass
class ChatResponse:
    """Chat 响应"""
    content: str
    model: str
    provider: str
    usage: TokenUsage = field(default_factory=TokenUsage)
    raw_response: Optional[dict] = None
    latency_ms: int = 0
    error: Optional[str] = None


@dataclass
class ChatMessage:
    """Chat 消息"""
    role: str  # system, user, assistant
    content: str


class BaseProvider(ABC):
    """Provider 基类"""
    
    name: str = "base"
    
    @abstractmethod
    def chat(
        self,
        messages: list[ChatMessage],
        model: Optional[str] = None,
        temperature: float = 0.7,
        max_tokens: Optional[int] = None,
        **kwargs,
    ) -> ChatResponse:
        """
        发送对话请求
        
        Args:
            messages: 消息列表
            model: 模型名称 (可选)
            temperature: 温度参数
            max_tokens: 最大输出 token 数
            **kwargs: 其他参数
            
        Returns:
            ChatResponse: 响应对象
        """
        pass
    
    @abstractmethod
    def list_models(self) -> list[str]:
        """列出可用模型"""
        pass
    
    @abstractmethod
    def estimate_tokens(self, text: str) -> int:
        """估算 token 数量"""
        pass
    
    def test_connection(self) -> tuple[bool, str]:
        """
        测试连接
        
        Returns:
            (success, message)
        """
        try:
            models = self.list_models()
            if models:
                return True, f"连接成功，可用模型: {len(models)}"
            return False, "未获取到模型列表"
        except Exception as e:
            return False, f"连接失败: {str(e)}"
