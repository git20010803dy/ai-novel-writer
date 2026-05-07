"""插件系统"""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, Callable, Optional
from pathlib import Path
import importlib.util
import sys


@dataclass
class PluginMetadata:
    """插件元数据"""
    name: str
    version: str
    author: str = ""
    description: str = ""
    dependencies: list[str] = field(default_factory=list)


class Plugin(ABC):
    """插件基类"""
    
    metadata: PluginMetadata
    
    @abstractmethod
    def on_load(self):
        """插件加载时调用"""
        pass
    
    @abstractmethod
    def on_unload(self):
        """插件卸载时调用"""
        pass
    
    def on_chapter_start(self, chapter_title: str, overview: str) -> dict:
        """
        章节开始时调用
        
        Args:
            chapter_title: 章节标题
            overview: 章节概述
            
        Returns:
            dict: 返回的数据会添加到上下文中
        """
        return {}
    
    def on_chapter_complete(self, chapter_title: str, content: str) -> dict:
        """
        章节完成时调用
        
        Args:
            chapter_title: 章节标题
            content: 章节内容
            
        Returns:
            dict: 返回的数据会添加到上下文中
        """
        return {}
    
    def before_write(self, context: dict) -> dict:
        """
        写作前修改上下文
        
        Args:
            context: 当前上下文
            
        Returns:
            dict: 修改后的上下文
        """
        return context
    
    def after_write(self, content: str) -> str:
        """
        写作后修改内容
        
        Args:
            content: 生成的内容
            
        Returns:
            str: 修改后的内容
        """
        return content


class PluginRegistry:
    """插件注册表"""
    
    _instance = None
    
    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._instance._initialized = False
        return cls._instance
    
    def __init__(self):
        if self._initialized:
            return
        self._plugins: dict[str, Plugin] = {}
        self._hooks: dict[str, list[Callable]] = {
            "chapter_start": [],
            "chapter_complete": [],
            "before_write": [],
            "after_write": [],
        }
        self._initialized = True
    
    def register(self, plugin: Plugin):
        """注册插件"""
        name = plugin.metadata.name
        self._plugins[name] = plugin
        
        # 注册钩子
        if hasattr(plugin, 'on_chapter_start'):
            self._hooks["chapter_start"].append(plugin.on_chapter_start)
        if hasattr(plugin, 'on_chapter_complete'):
            self._hooks["chapter_complete"].append(plugin.on_chapter_complete)
        if hasattr(plugin, 'before_write'):
            self._hooks["before_write"].append(plugin.before_write)
        if hasattr(plugin, 'after_write'):
            self._hooks["after_write"].append(plugin.after_write)
    
    def unregister(self, name: str) -> bool:
        """注销插件"""
        if name not in self._plugins:
            return False
        
        plugin = self._plugins[name]
        del self._plugins[name]
        
        # 移除钩子
        for hook_list in self._hooks.values():
            if plugin.on_chapter_start in hook_list:
                hook_list.remove(plugin.on_chapter_start)
            if plugin.on_chapter_complete in hook_list:
                hook_list.remove(plugin.on_chapter_complete)
            if hasattr(plugin, 'before_write') and plugin.before_write in hook_list:
                hook_list.remove(plugin.before_write)
            if hasattr(plugin, 'after_write') and plugin.after_write in hook_list:
                hook_list.remove(plugin.after_write)
        
        return True
    
    def get(self, name: str) -> Optional[Plugin]:
        """获取插件"""
        return self._plugins.get(name)
    
    def list_all(self) -> dict[str, Plugin]:
        """列出所有插件"""
        return dict(self._plugins)
    
    def trigger(self, hook_name: str, *args, **kwargs) -> Any:
        """触发钩子"""
        results = []
        for hook in self._hooks.get(hook_name, []):
            try:
                result = hook(*args, **kwargs)
                results.append(result)
            except Exception as e:
                print(f"Plugin hook error in {hook_name}: {e}")
        return results


def load_plugin_from_file(plugin_path: Path) -> Optional[Plugin]:
    """
    从文件加载插件
    
    Args:
        plugin_path: 插件文件路径
        
    Returns:
        Plugin 实例
    """
    spec = importlib.util.spec_from_file_location("plugin", plugin_path)
    if spec is None or spec.loader is None:
        return None
    
    module = importlib.util.module_from_spec(spec)
    sys.modules["plugin"] = module
    spec.loader.exec_module(module)
    
    # 查找 Plugin 子类
    for attr_name in dir(module):
        attr = getattr(module, attr_name)
        if isinstance(attr, type) and issubclass(attr, Plugin) and attr != Plugin:
            return attr()
    
    return None


def get_plugin_registry() -> PluginRegistry:
    """获取插件注册表"""
    return PluginRegistry()
