"""测试 Provider 模块"""

import pytest
from novel_agent.models.provider import BaseProvider, ChatMessage, ChatResponse, TokenUsage
from novel_agent.models.factory import get_provider, list_providers


class TestChatMessage:
    def test_create_message(self):
        msg = ChatMessage(role="user", content="Hello")
        assert msg.role == "user"
        assert msg.content == "Hello"


class TestChatResponse:
    def test_create_response(self):
        response = ChatResponse(
            content="Hello, world!",
            model="gpt-3.5-turbo",
            provider="openai",
            usage=TokenUsage(
                prompt_tokens=10,
                completion_tokens=5,
                total_tokens=15,
            ),
            latency_ms=100,
        )
        
        assert response.content == "Hello, world!"
        assert response.model == "gpt-3.5-turbo"
        assert response.provider == "openai"
        assert response.usage.total_tokens == 15
        assert response.latency_ms == 100
        assert response.error is None


class TestProviderFactory:
    def test_list_providers(self):
        providers = list_providers()
        assert isinstance(providers, list)
        assert "openai" in providers
        assert "deepseek" in providers
        assert "minimax" in providers
        assert "ollama" in providers
    
    def test_get_builtin_provider(self):
        provider = get_provider("deepseek", api_key="test-key")
        assert provider is not None
        assert provider.name == "deepseek"
