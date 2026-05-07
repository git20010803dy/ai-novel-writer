"""Prompt 管理器 - 统一加载和渲染 prompts.yaml"""

import yaml
import re
from pathlib import Path
from typing import Any, Optional
from dataclasses import dataclass


@dataclass
class PromptConfig:
    """单个 Prompt 配置"""
    description: str
    temperature: float
    max_tokens: Optional[int]  # None 表示不限制
    system_prompt: str
    user_template: str


class PromptManager:
    """
    统一管理所有 Prompt 模板。
    
    使用方式:
        pm = PromptManager()
        
        # 获取配置
        config = pm.get_config("chapter_writing")
        messages = config.build_messages(
            character_name="沈墨白",
            chapter_title="第1章"
        )
        
        # 或者直接获取渲染后的 prompt
        system = pm.render("chapter_writing", "system", **kwargs)
        user = pm.render("chapter_writing", "user", **kwargs)
    """
    
    _instance: Optional["PromptManager"] = None
    
    def __init__(self, prompts_file: Optional[Path] = None):
        """
        初始化 Prompt 管理器。
        
        Args:
            prompts_file: prompts.yaml 文件路径，默认使用内置路径
        """
        if prompts_file is None:
            prompts_file = Path(__file__).parent / "prompts.yaml"
        
        self.prompts_file = prompts_file
        self._configs: dict[str, PromptConfig] = {}
        self._load()
    
    @classmethod
    def get_instance(cls) -> "PromptManager":
        """获取单例实例"""
        if cls._instance is None:
            cls._instance = cls()
        return cls._instance
    
    def _load(self):
        """从 YAML 文件加载 Prompt 配置"""
        if not self.prompts_file.exists():
            raise FileNotFoundError(f"Prompts file not found: {self.prompts_file}")
        
        with open(self.prompts_file, "r", encoding="utf-8") as f:
            data = yaml.safe_load(f)
        
        for name, cfg in data.items():
            self._configs[name] = PromptConfig(
                description=cfg.get("description", ""),
                temperature=cfg.get("temperature", 0.7),
                max_tokens=cfg.get("max_tokens", None),  # None 表示不限制
                system_prompt=cfg.get("system_prompt", ""),
                user_template=cfg.get("user_template", ""),
            )
    
    def get_config(self, name: str) -> PromptConfig:
        """获取指定名称的 Prompt 配置"""
        if name not in self._configs:
            raise KeyError(f"Unknown prompt: {name}. Available: {list(self._configs.keys())}")
        return self._configs[name]
    
    def render(self, name: str, part: str = "all", **kwargs) -> str:
        """
        渲染 Prompt 模板。
        
        Args:
            name: Prompt 名称
            part: "system" | "user" | "all"
            **kwargs: 模板变量
            
        Returns:
            渲染后的 Prompt 字符串
        """
        config = self.get_config(name)
        
        if part == "system":
            return self._render_template(config.system_prompt, kwargs)
        elif part == "user":
            return self._render_template(config.user_template, kwargs)
        else:
            system = self._render_template(config.system_prompt, kwargs)
            user = self._render_template(config.user_template, kwargs)
            return system + "\n\n" + user
    
    def _render_template(self, template: str, variables: dict[str, Any]) -> str:
        """
        渲染单个模板，处理 {var} 占位符。
        
        Args:
            template: 模板字符串
            variables: 变量字典
            
        Returns:
            渲染后的字符串
        """
        result = template
        
        # 替换简单变量 {var}
        for key, value in variables.items():
            placeholder = "{" + key + "}"
            if placeholder in result:
                result = result.replace(placeholder, str(value))
        
        # 清理未替换的占位符（保留原样）
        return result
    
    def build_messages(self, name: str, **kwargs) -> list[dict]:
        """
        构建消息列表（用于 API 调用）。
        
        Args:
            name: Prompt 名称
            **kwargs: 模板变量
            
        Returns:
            [{"role": "system", "content": ...}, {"role": "user", "content": ...}]
        """
        config = self.get_config(name)
        
        system = self._render_template(config.system_prompt, kwargs)
        user = self._render_template(config.user_template, kwargs)
        
        return [
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ]
    
    def get_generation_params(self, name: str) -> dict[str, Any]:
        """
        获取生成参数（temperature, max_tokens）。
        
        Args:
            name: Prompt 名称
            
        Returns:
            {"temperature": 0.7, "max_tokens": 2000}
        """
        config = self.get_config(name)
        return {
            "temperature": config.temperature,
            "max_tokens": config.max_tokens,
        }
    
    def list_prompts(self) -> list[str]:
        """列出所有可用的 Prompt 名称"""
        return list(self._configs.keys())
    
    def reload(self):
        """重新加载配置文件"""
        self._configs.clear()
        self._load()
