"""记忆提取器 - 从章节内容中提取角色记忆"""

import re
import uuid
from datetime import datetime
from pathlib import Path
from typing import Optional

from novel_agent.models.provider import BaseProvider, ChatMessage, ChatResponse
from novel_agent.memory.character import CharacterCard, CharacterMemory, MemoryBlock


class MemoryExtractor:
    """记忆提取器"""
    
    def __init__(self, provider: BaseProvider, prompt_manager: Optional["PromptManager"] = None):
        self.provider = provider
        self.prompt_manager = prompt_manager
        if prompt_manager is None:
            from novel_agent.prompts import PromptManager
            self.prompt_manager = PromptManager.get_instance()
    
    def extract(
        self,
        character: CharacterCard,
        chapter_content: str,
        chapter_name: str,
        existing_memory: Optional[CharacterMemory] = None,
    ) -> list[MemoryBlock]:
        """
        从章节内容中提取角色记忆
        
        Args:
            character: 角色卡
            chapter_content: 章节内容
            chapter_name: 章节名称
            existing_memory: 已有的角色记忆
            
        Returns:
            提取的记忆块列表
        """
        # 获取生成参数
        params = self.prompt_manager.get_generation_params("memory_extraction")
        
        # 构建消息
        messages = self.prompt_manager.build_messages(
            "memory_extraction",
            id=str(uuid.uuid4())[:8],
            date=datetime.now().strftime("%Y-%m-%d"),
            chapter=chapter_name,
            character_name=character.name,
            character_role=character.role,
            character_personality=character.personality,
            character_background=character.background,
            existing_memories=existing_memory.get_all_content() if existing_memory else "暂无已有记忆",
            chapter_content=chapter_content[:8000],
        )
        
        # 调用 LLM
        response = self.provider.chat(
            messages=[ChatMessage(**m) for m in messages],
            temperature=params["temperature"],
            max_tokens=params["max_tokens"],
        )
        
        if response.error:
            raise Exception(f"记忆提取失败: {response.error}")
        
        # 解析响应
        return self._parse_extraction_response(
            response.content,
            chapter_name,
        )
    
    def _parse_extraction_response(
        self,
        content: str,
        chapter_name: str,
    ) -> list[MemoryBlock]:
        """解析提取响应"""
        blocks = []
        
        # 查找所有 <memory> 标签
        pattern = r'<memory[^>]*>(.*?)</memory>'
        
        for match in re.finditer(pattern, content, re.DOTALL):
            block_content = match.group(1).strip()
            
            if block_content:
                blocks.append(MemoryBlock(
                    id=str(uuid.uuid4())[:8],
                    date=datetime.now().strftime("%Y-%m-%d"),
                    chapter=chapter_name,
                    content=block_content,
                ))
        
        return blocks
