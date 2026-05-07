"""DeepSeek Provider"""

from novel_agent.models.openai_provider import OpenAICompatibleProvider


class DeepSeekProvider(OpenAICompatibleProvider):
    """DeepSeek API Provider"""
    
    name: str = "deepseek"
    
    def __init__(self, api_key: str, default_model: str = "deepseek-chat"):
        super().__init__(
            api_key=api_key,
            base_url="https://api.deepseek.com",
            name="deepseek",
            default_model=default_model,
        )
