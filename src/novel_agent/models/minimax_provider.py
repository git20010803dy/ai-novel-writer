"""MiniMax Provider"""

from novel_agent.models.openai_provider import OpenAICompatibleProvider


class MiniMaxProvider(OpenAICompatibleProvider):
    """MiniMax API Provider"""
    
    name: str = "minimax"
    
    def __init__(self, api_key: str, default_model: str = "MiniMax-Text-01"):
        super().__init__(
            api_key=api_key,
            base_url="https://api.minimaxi.com",
            name="minimax",
            default_model=default_model,
        )
