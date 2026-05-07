"""上下文构建器"""

from typing import Optional, Union

from novel_agent.models.provider import BaseProvider
from novel_agent.models.provider import ChatMessage
from novel_agent.memory.character import CharacterCard, CharacterMemory
from novel_agent.memory.retriever import MemoryRetriever
from novel_agent.memory.vector_retriever import VectorMemoryRetriever, HybridRetriever
from novel_agent.world.state import WorldState


class ContextBuilder:
    """上下文构建器"""
    
    def __init__(
        self,
        character: CharacterCard,
        memory: CharacterMemory,
        world: WorldState,
        retriever: Optional[Union[MemoryRetriever, VectorMemoryRetriever, HybridRetriever]] = None,
        provider: Optional[BaseProvider] = None,
        prompt_manager: Optional["PromptManager"] = None,
    ):
        """
        初始化上下文构建器
        
        Args:
            character: 角色卡
            memory: 角色记忆
            world: 世界状态
            retriever: 检索器 (如果不提供，使用 HybridRetriever)
            provider: LLM Provider (用于向量检索)
            prompt_manager: Prompt 管理器
        """
        self.character = character
        self.memory = memory
        self.world = world
        self.provider = provider
        
        # Prompt 管理器
        if prompt_manager is None:
            from novel_agent.prompts import PromptManager
            prompt_manager = PromptManager.get_instance()
        self.prompt_manager = prompt_manager
        
        # 如果没有提供检索器，创建一个
        if retriever is None:
            # 使用混合检索器，结合向量和关键词检索
            if provider:
                self.retriever = HybridRetriever(memory, provider)
            else:
                self.retriever = MemoryRetriever(memory)
        else:
            self.retriever = retriever
    
    def build_system_prompt(
        self,
        chapter_overview: str,
        writing_style: str = "",
    ) -> str:
        """
        构建 System Prompt (保持向后兼容)
        
        Args:
            chapter_overview: 本章概述
            writing_style: 写作风格要求
            
        Returns:
            构建好的 System Prompt
        """
        parts = []
        
        # 角色设定
        parts.append(self._build_character_section())
        
        # 世界设定
        parts.append(self._build_world_section())
        
        # 相关记忆
        parts.append(self._build_memory_section(chapter_overview))
        
        # 本章要求
        parts.append(self._build_chapter_section(chapter_overview, writing_style))
        
        return "\n\n".join(parts)
    
    def build_messages(
        self,
        user_input: str,
        chapter_overview: str = "",
        writing_style: str = "",
    ) -> list[ChatMessage]:
        """
        构建完整的消息列表（使用 PromptManager）
        
        Args:
            user_input: 用户输入
            chapter_overview: 本章概述
            writing_style: 写作风格
            
        Returns:
            消息列表
        """
        # 检索相关记忆
        memories = self.retriever.retrieve(chapter_overview, top_k=5)
        memories_str = self._format_memories(memories)
        
        # 构建世界上下文
        world_context = self._build_world_section()
        
        # 构建角色核心特质
        core_traits = "\n".join(
            f"- {t.trait}: {t.example}" for t in self.character.core_traits
        ) if self.character.core_traits else "无"
        
        # 构建语言风格
        speech_parts = []
        if self.character.speech_style:
            speech_parts.append(f"风格: {self.character.speech_style}")
        if self.character.vocabulary:
            speech_parts.append(f"词汇: {self.character.vocabulary}")
        speech_str = "\n".join(speech_parts) if speech_parts else "待定"
        
        messages = self.prompt_manager.build_messages(
            "chapter_writing",
            character_name=self.character.name,
            character_role=self.character.role,
            character_personality=self.character.personality,
            character_background=self.character.background,
            core_traits=core_traits,
            speech_style=speech_str,
            location=self.character.state.location,
            mood=self.character.state.mood,
            goal=self.character.state.goal,
            chapter_overview=chapter_overview,
            world_context=world_context,
            relevant_memories=memories_str,
            chapter_title="",  # 由调用方传入 user_input
        )
        
        # 替换 user 部分
        for i, m in enumerate(messages):
            if m["role"] == "user":
                messages[i]["content"] = user_input
        
        return [ChatMessage(**m) for m in messages]
    
    def _format_memories(self, memories) -> str:
        """格式化记忆"""
        if not memories:
            return "暂无相关记忆。"
        
        parts = []
        for mem in memories:
            parts.append(f"<memory chapter=\"{mem.chapter}\" date=\"{mem.date}\">")
            parts.append(mem.content)
            parts.append("</memory>")
            parts.append("")
        
        return "\n".join(parts)
    
    def build_system_prompt(
        self,
        chapter_overview: str,
        writing_style: str = "",
    ) -> str:
        """
        构建 System Prompt
        
        Args:
            chapter_overview: 本章概述
            writing_style: 写作风格要求
            
        Returns:
            构建好的 System Prompt
        """
        parts = []
        
        # 角色设定
        parts.append(self._build_character_section())
        
        # 世界设定
        parts.append(self._build_world_section())
        
        # 相关记忆
        parts.append(self._build_memory_section(chapter_overview))
        
        # 本章要求
        parts.append(self._build_chapter_section(chapter_overview, writing_style))
        
        return "\n\n".join(parts)
    
    def _build_character_section(self) -> str:
        """构建角色设定部分"""
        parts = [
            f"# 角色设定: {self.character.name}",
            f"定位: {self.character.role}",
            f"年龄: {self.character.age}",
            f"性别: {self.character.gender}",
            "",
            "## 外貌",
            self.character.appearance or "待补充",
            "",
            "## 性格",
            self.character.personality or "待补充",
            "",
            "## 背景",
            self.character.background or "待补充",
            "",
        ]
        
        # 语言风格
        if self.character.speech_style:
            parts.extend(["## 语言风格", self.character.speech_style, ""])
        
        # 核心特质
        if self.character.core_traits:
            parts.append("## 核心特质")
            for trait in self.character.core_traits:
                parts.append(f"- {trait.trait}: {trait.example}")
            parts.append("")
        
        # 当前状态
        state = self.character.state
        parts.extend([
            "## 当前状态",
            f"位置: {state.location}",
            f"情绪: {state.mood}",
            f"目标: {state.goal}",
            "",
        ])
        
        return "\n".join(parts)
    
    def _build_world_section(self) -> str:
        """构建世界设定部分"""
        parts = ["# 世界设定"]
        
        # 元信息
        if self.world.meta:
            parts.append(f"作品类型: {self.world.meta.get('genre', '未知')}")
            parts.append(f"时间线: {self.world.meta.get('timeline', '未知')}")
            parts.append("")
        
        # 当前活跃场景
        active_scenes = [s for s in self.world.scenes.values() if s.status == "活跃"]
        if active_scenes:
            parts.append("## 当前场景")
            for scene in active_scenes:
                parts.append(f"- {scene.name} ({scene.location})")
            parts.append("")
        
        return "\n".join(parts)
    
    def _build_memory_section(self, query: str) -> str:
        """构建记忆部分"""
        memories = self.retriever.retrieve(query, top_k=5)
        
        if not memories:
            return "# 相关记忆\n\n暂无相关记忆。"
        
        parts = ["# 相关记忆"]
        
        for mem in memories:
            parts.append(f"<memory chapter=\"{mem.chapter}\" date=\"{mem.date}\">")
            parts.append(mem.content)
            parts.append("</memory>")
            parts.append("")
        
        return "\n".join(parts)
    
    def _build_chapter_section(
        self,
        chapter_overview: str,
        writing_style: str,
    ) -> str:
        """构建本章要求部分"""
        parts = [
            "# 本章写作要求",
            "",
            "## 本章概述",
            chapter_overview,
            "",
        ]
        
        if writing_style:
            parts.extend([
                "## 写作风格",
                writing_style,
                "",
            ])
        
        return "\n".join(parts)
    
    def build_messages(
        self,
        user_input: str,
        chapter_overview: str = "",
        writing_style: str = "",
    ) -> list[ChatMessage]:
        """
        构建完整的消息列表
        
        Args:
            user_input: 用户输入
            chapter_overview: 本章概述
            writing_style: 写作风格
            
        Returns:
            消息列表
        """
        system_prompt = self.build_system_prompt(chapter_overview, writing_style)
        
        return [
            ChatMessage(role="system", content=system_prompt),
            ChatMessage(role="user", content=user_input),
        ]
