"""章节写作引擎"""

from pathlib import Path
from typing import Optional, Callable

from novel_agent.models.provider import BaseProvider, ChatMessage
from novel_agent.memory.character import CharacterCard, CharacterMemory
from novel_agent.memory.extractor import MemoryExtractor
from novel_agent.world.state import WorldState
from novel_agent.context.builder import ContextBuilder
from novel_agent.prompts import PromptManager


class ChapterWriter:
    """章节写作引擎"""
    
    def __init__(
        self,
        provider: BaseProvider,
        character: CharacterCard,
        memory: CharacterMemory,
        world: WorldState,
        output_dir: Path,
        prompt_manager: Optional[PromptManager] = None,
    ):
        self.provider = provider
        self.character = character
        self.memory = memory
        self.world = world
        self.output_dir = output_dir
        self.output_dir.mkdir(parents=True, exist_ok=True)
        
        self.prompt_manager = prompt_manager or PromptManager.get_instance()
        self.extractor = MemoryExtractor(provider, prompt_manager=self.prompt_manager)
        self.builder = ContextBuilder(character, memory, world, prompt_manager=self.prompt_manager)
    
    def write_chapter(
        self,
        chapter_title: str,
        chapter_overview: str,
        writing_style: str = "",
        on_progress: Optional[Callable[[str], None]] = None,
    ) -> str:
        """
        写作章节
        
        Args:
            chapter_title: 章节标题
            chapter_overview: 章节概述
            writing_style: 写作风格要求
            on_progress: 进度回调函数
            
        Returns:
            生成的章节内容
        """
        if on_progress:
            on_progress("正在构建上下文...")
        
        # 从 PromptManager 获取生成参数
        params = self.prompt_manager.get_generation_params("chapter_writing")
        
        # 构建消息
        messages = self.builder.build_messages(
            user_input=f"请根据以上设定，写作《{chapter_title}》。\n\n要求：\n1. 内容要符合章节概述的剧情走向\n2. 保持角色性格一致性\n3. 注重细节描写和情感表达\n4. 保持语言风格统一\n\n请直接输出章节正文，不需要额外说明。",
            chapter_overview=chapter_overview,
            writing_style=writing_style,
        )
        
        if on_progress:
            on_progress("正在生成内容...")
        
        # 调用 LLM
        response = self.provider.chat(
            messages=messages,
            temperature=params["temperature"],
            max_tokens=params["max_tokens"],
        )
        
        if response.error:
            raise Exception(f"写作失败: {response.error}")
        
        content = response.content
        
        if on_progress:
            on_progress("正在提取角色记忆...")
        
        # 提取记忆
        try:
            memory_blocks = self.extractor.extract(
                character=self.character,
                chapter_content=content,
                chapter_name=chapter_title,
                existing_memory=self.memory,
            )
            
            # 保存记忆
            for block in memory_blocks:
                self.memory.add_block(block)
            self.memory.save()
            
        except Exception as e:
            # 记忆提取失败不影响写作
            pass
        
        if on_progress:
            on_progress("写作完成")
        
        return content
    
    def save_chapter(self, chapter_title: str, content: str, overview: str = ""):
        """保存章节到文件"""
        # 生成文件名
        safe_title = chapter_title.replace(" ", "_").replace("/", "_")
        file_path = self.output_dir / f"{safe_title}.md"
        
        file_content = f"""# {chapter_title}

## 章节概述
{overview}

---

## 正文

{content}
"""
        
        file_path.write_text(file_content, encoding="utf-8")
        
        return file_path
