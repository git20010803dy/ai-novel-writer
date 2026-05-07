"""上下文引擎 - 管理和优化上下文"""

from dataclasses import dataclass
from typing import Optional

from novel_agent.memory.character import CharacterCard, CharacterMemory
from novel_agent.memory.retriever import MemoryRetriever
from novel_agent.world.state import WorldState
from novel_agent.context.builder import ContextBuilder


@dataclass
class ContextStats:
    """上下文统计"""
    estimated_tokens: int
    character_count: int
    memory_blocks: int
    world_elements: int


class ContextEngine:
    """
    上下文引擎
    
    负责:
    1. 上下文构建
    2. 上下文压缩
    3. 重要性评估
    4. 遗忘机制
    """
    
    # 上下文大小限制
    DEFAULT_TOKEN_LIMIT = 128000
    WARNING_THRESHOLD = 0.8  # 80% 时发出警告
    
    def __init__(
        self,
        character: CharacterCard,
        memory: CharacterMemory,
        world: WorldState,
        token_limit: int = DEFAULT_TOKEN_LIMIT,
    ):
        self.character = character
        self.memory = memory
        self.world = world
        self.token_limit = token_limit
        
        self.retriever = MemoryRetriever(memory)
        self.builder = ContextBuilder(character, memory, world, self.retriever)
    
    def build_context(
        self,
        chapter_overview: str = "",
        writing_style: str = "",
        additional_context: str = "",
    ) -> tuple[str, ContextStats]:
        """
        构建上下文
        
        Returns:
            (context_string, stats)
        """
        context_parts = []
        total_tokens = 0
        
        # 1. 角色设定 (高优先级)
        char_context = self.builder._build_character_section()
        char_tokens = self._estimate_tokens(char_context)
        
        if total_tokens + char_tokens <= self.token_limit * 0.3:  # 角色设定不超过 30%
            context_parts.append(char_context)
            total_tokens += char_tokens
        
        # 2. 世界设定 (中优先级)
        world_context = self.builder._build_world_section()
        world_tokens = self._estimate_tokens(world_context)
        
        if total_tokens + world_tokens <= self.token_limit * 0.4:
            context_parts.append(world_context)
            total_tokens += world_tokens
        
        # 3. 相关记忆 (根据相关性召回)
        memories = self.retriever.retrieve(chapter_overview, top_k=5)
        memory_context = self.builder._build_memory_section(chapter_overview)
        memory_tokens = self._estimate_tokens(memory_context)
        
        if total_tokens + memory_tokens <= self.token_limit * 0.3:
            context_parts.append(memory_context)
            total_tokens += memory_tokens
        
        # 4. 额外上下文
        if additional_context:
            add_tokens = self._estimate_tokens(additional_context)
            if total_tokens + add_tokens <= self.token_limit * 0.2:
                context_parts.append(additional_context)
                total_tokens += add_tokens
        
        stats = ContextStats(
            estimated_tokens=total_tokens,
            character_count=len(char_context),
            memory_blocks=len(memories),
            world_elements=len(self.world.scenes),
        )
        
        return "\n\n".join(context_parts), stats
    
    def check_overflow(self, stats: ContextStats) -> bool:
        """检查是否超出限制"""
        return stats.estimated_tokens > self.token_limit * self.WARNING_THRESHOLD
    
    def _estimate_tokens(self, text: str) -> int:
        """估算 token 数量 (粗略)"""
        # 中文约 2 字符/token，英文约 4 字符/token
        chinese_chars = sum(1 for c in text if '\u4e00' <= c <= '\u9fff')
        other_chars = len(text) - chinese_chars
        return chinese_chars // 2 + other_chars // 4
