"""Provider 工厂"""

from typing import Optional, Type
from novel_agent.models.provider import BaseProvider, ChatMessage, ChatResponse
from novel_agent.models.openai_provider import OpenAICompatibleProvider
from novel_agent.models.deepseek_provider import DeepSeekProvider
from novel_agent.models.minimax_provider import MiniMaxProvider
from novel_agent.models.ollama_provider import OllamaProvider
from novel_agent.config import ProviderRegistry, ProviderConfig, get_provider_registry


# Provider 注册表
_PROVIDERS: dict[str, Type[BaseProvider]] = {
    "openai": OpenAICompatibleProvider,  # 通用 OpenAI 兼容
    "deepseek": DeepSeekProvider,
    "minimax": MiniMaxProvider,
    "ollama": OllamaProvider,
}


def register_provider(name: str, provider_class: Type[BaseProvider]):
    """
    注册自定义 Provider
    
    Args:
        name: Provider 名称
        provider_class: Provider 类
    """
    _PROVIDERS[name] = provider_class


def get_provider(
    name: str,
    api_key: Optional[str] = None,
    base_url: Optional[str] = None,
    **kwargs,
) -> Optional[BaseProvider]:
    """
    获取 Provider 实例
    
    Args:
        name: Provider 名称
        api_key: API Key (可选，会从注册表配置中读取)
        base_url: Base URL (可选)
        **kwargs: 其他参数
        
    Returns:
        Provider 实例
    """
    # 如果是内置 Provider
    if name in _PROVIDERS:
        provider_class = _PROVIDERS[name]
        
        if name == "openai":
            return provider_class(
                api_key=api_key or "",
                base_url=base_url or "https://api.openai.com/v1",
                name=name,
            )
        elif name == "deepseek":
            return provider_class(api_key=api_key or "")
        elif name == "minimax":
            return provider_class(api_key=api_key or "")
        elif name == "ollama":
            return provider_class(base_url=base_url or "http://localhost:11434")
    
    # 如果是用户自定义 Provider，从注册表获取配置
    registry = get_provider_registry()
    config = registry.get(name)
    
    if config:
        return OpenAICompatibleProvider(
            api_key=api_key or config.api_key,
            base_url=base_url or config.base_url,
            name=name,
            models=config.models,
            default_model=config.models[0] if config.models else None,
        )
    
    return None


def list_providers() -> list[str]:
    """列出所有已注册的 Provider 名称"""
    registry = get_provider_registry()
    custom_providers = list(registry.list_all().keys())
    return list(_PROVIDERS.keys()) + custom_providers


def create_provider_from_config(config: ProviderConfig) -> BaseProvider:
    """
    从配置创建 Provider
    
    Args:
        config: Provider 配置
        
    Returns:
        Provider 实例
    """
    # 先尝试内置 Provider
    if config.name in _PROVIDERS:
        return get_provider(config.name, api_key=config.api_key)
    
    # 否则使用 OpenAI 兼容模式
    return OpenAICompatibleProvider(
        api_key=config.api_key,
        base_url=config.base_url,
        name=config.name,
    )
