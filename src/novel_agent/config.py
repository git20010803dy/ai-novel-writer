"""配置管理模块"""

import os
import yaml
from pathlib import Path
from dataclasses import dataclass, field
from typing import Optional
from dotenv import load_dotenv

load_dotenv()

# 默认配置目录
DEFAULT_CONFIG_DIR = Path.home() / ".novel-agent"
DEFAULT_CONFIG_FILE = DEFAULT_CONFIG_DIR / "config.yaml"
DEFAULT_PROVIDERS_FILE = DEFAULT_CONFIG_DIR / "providers.yaml"
DEFAULT_DATA_DIR = Path.cwd() / "data"


@dataclass
class ProviderConfig:
    """Provider 配置"""
    name: str
    api_key: str
    base_url: str
    models: list[str] = field(default_factory=list)
    enabled: bool = True

    @classmethod
    def from_dict(cls, data: dict) -> "ProviderConfig":
        return cls(
            name=data.get("name", ""),
            api_key=data.get("api_key", ""),
            base_url=data.get("base_url", ""),
            models=data.get("models", []),
            enabled=data.get("enabled", True),
        )

    def to_dict(self) -> dict:
        return {
            "name": self.name,
            "api_key": self.api_key,
            "base_url": self.base_url,
            "models": self.models,
            "enabled": self.enabled,
        }


@dataclass
class AppConfig:
    """应用配置"""
    default_provider: str = "openai"
    default_model: str = "gpt-3.5-turbo"
    data_dir: Path = DEFAULT_DATA_DIR
    log_level: str = "INFO"

    @classmethod
    def load(cls, path: Optional[Path] = None) -> "AppConfig":
        """从文件加载配置"""
        config_path = path or DEFAULT_CONFIG_FILE
        if not config_path.exists():
            return cls()
        
        with open(config_path, "r", encoding="utf-8") as f:
            data = yaml.safe_load(f) or {}
        
        return cls(
            default_provider=data.get("default_provider", "openai"),
            default_model=data.get("default_model", "gpt-3.5-turbo"),
            data_dir=Path(data.get("data_dir", str(DEFAULT_DATA_DIR))),
            log_level=data.get("log_level", "INFO"),
        )

    def save(self, path: Optional[Path] = None):
        """保存配置到文件"""
        config_path = path or DEFAULT_CONFIG_FILE
        config_path.parent.mkdir(parents=True, exist_ok=True)
        
        with open(config_path, "w", encoding="utf-8") as f:
            yaml.dump(
                {
                    "default_provider": self.default_provider,
                    "default_model": self.default_model,
                    "data_dir": str(self.data_dir),
                    "log_level": self.log_level,
                },
                f,
                allow_unicode=True,
            )


class ProviderRegistry:
    """Provider 注册表"""
    
    _instance = None
    
    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._instance._initialized = False
        return cls._instance
    
    def __init__(self):
        if self._initialized:
            return
        self._providers: dict[str, ProviderConfig] = {}
        self._initialized = True
        self._load()
    
    def _load(self):
        """从文件加载 Provider 配置"""
        if not DEFAULT_PROVIDERS_FILE.exists():
            return
        
        with open(DEFAULT_PROVIDERS_FILE, "r", encoding="utf-8") as f:
            data = yaml.safe_load(f) or {}
        
        providers = data.get("providers", {})
        for name, config in providers.items():
            # 支持环境变量
            api_key = config.get("api_key", "")
            if api_key.startswith("${") and api_key.endswith("}"):
                env_var = api_key[2:-1]
                api_key = os.getenv(env_var, "")
            
            self._providers[name] = ProviderConfig(
                name=name,
                api_key=api_key,
                base_url=config.get("base_url", ""),
                models=config.get("models", []),
                enabled=config.get("enabled", True),
            )
    
    def _save(self):
        """保存 Provider 配置到文件"""
        DEFAULT_PROVIDERS_FILE.parent.mkdir(parents=True, exist_ok=True)
        
        providers_data = {}
        for name, provider in self._providers.items():
            providers_data[name] = provider.to_dict()
        
        with open(DEFAULT_PROVIDERS_FILE, "w", encoding="utf-8") as f:
            yaml.dump({"providers": providers_data}, f, allow_unicode=True)
    
    def add(self, provider: ProviderConfig):
        """添加 Provider"""
        self._providers[provider.name] = provider
        self._save()
    
    def remove(self, name: str) -> bool:
        """删除 Provider"""
        if name in self._providers:
            del self._providers[name]
            self._save()
            return True
        return False
    
    def get(self, name: str) -> Optional[ProviderConfig]:
        """获取 Provider"""
        return self._providers.get(name)
    
    def list_all(self) -> dict[str, ProviderConfig]:
        """列出所有 Provider"""
        return dict(self._providers)
    
    def list_enabled(self) -> dict[str, ProviderConfig]:
        """列出已启用的 Provider"""
        return {k: v for k, v in self._providers.items() if v.enabled}
    
    def update(self, name: str, **kwargs):
        """更新 Provider"""
        if name in self._providers:
            provider = self._providers[name]
            for key, value in kwargs.items():
                if hasattr(provider, key):
                    setattr(provider, key, value)
            self._save()


def get_config() -> AppConfig:
    """获取应用配置"""
    return AppConfig.load()


def get_provider_registry() -> ProviderRegistry:
    """获取 Provider 注册表"""
    return ProviderRegistry()
