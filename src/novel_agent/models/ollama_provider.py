"""Ollama Provider (本地)"""

from novel_agent.models.openai_provider import OpenAICompatibleProvider


class OllamaProvider(OpenAICompatibleProvider):
    """Ollama 本地模型 Provider"""
    
    name: str = "ollama"
    
    def __init__(self, base_url: str = "http://localhost:11434", default_model: str = "llama3"):
        super().__init__(
            api_key="",  # Ollama 不需要 API Key
            base_url=base_url,
            name="ollama",
            default_model=default_model,
        )
    
    def list_models(self) -> list[str]:
        """列出可用模型"""
        try:
            import httpx
            response = httpx.get(f"{self.base_url}/api/tags", timeout=5.0)
            response.raise_for_status()
            
            result = response.json()
            models = []
            
            if "models" in result:
                for item in result["models"]:
                    if "name" in item:
                        models.append(item["name"])
            
            return models
        except Exception:
            return []
