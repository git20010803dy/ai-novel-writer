"""书本管理系统 - 作为角色、世界观、章节的顶层容器"""

import uuid
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Optional
import yaml

from novel_agent.memory.character import CharacterCard, CharacterMemory
from novel_agent.world.state import WorldState
from novel_agent.plot.world import PlotWorld
from novel_agent.plot.engine import PlotEngine, SceneResult
from novel_agent.models.provider import BaseProvider
from novel_agent.book_chapter import Chapter, ChapterCollection, ChapterMetadata


class Book:
    """
    书本 - 角色、世界观、剧情的顶层容器
    
    一本书包含：
    - 元信息（标题、类型、简介）
    - 角色库（角色卡 + 记忆）
    - 世界设定
    - 章节列表
    - 散点场景列表
    """
    
    def __init__(
        self,
        title: str,
        genre: str = "未知",
        description: str = "",
        book_id: Optional[str] = None,
        path: Optional[Path] = None,
    ):
        self.id = book_id or str(uuid.uuid4())[:8]
        self.title = title
        self.genre = genre
        self.description = description
        self.created_at = datetime.now().isoformat()
        self.updated_at = self.created_at
        self.path = path
        
        # 角色库
        self.characters: dict[str, CharacterCard] = {}
        self.character_memories: dict[str, CharacterMemory] = {}
        
        # 世界设定
        self.world: Optional[PlotWorld] = None
        
        # 章节集合（支持版本控制）
        # 暂时设为空集合，等save/load时再初始化正确路径
        self.chapters: ChapterCollection = ChapterCollection(Path())  # 先用空集合
        self._chapters_path: Optional[Path] = None
        
        # 散点场景列表
        self.scenes: list[SceneResult] = []
        
        # 运行时（不保存）
        self._provider: Optional[BaseProvider] = None
        self._engine: Optional[PlotEngine] = None
        # 角色卡格式：legacy(单yaml) / new(三文件soul+memory+relationships)
        self._character_card_format: str = "legacy"
    
    @classmethod
    def create(
        cls,
        title: str,
        genre: str = "未知",
        description: str = "",
        path: Optional[Path] = None,
    ) -> "Book":
        """创建新书，并可选地保存到路径"""
        book = cls(title=title, genre=genre, description=description)
        if path:
            book.path = path
            book.save()
        return book
    
    @classmethod
    def load(cls, path: Path) -> "Book":
        """从 book.yaml 加载"""
        book_file = path / "book.yaml"
        if not book_file.exists():
            raise FileNotFoundError(f"book.yaml not found: {book_file}")
        
        with open(book_file, "r", encoding="utf-8") as f:
            data = yaml.safe_load(f)
        
        book = cls(
            title=data.get("title", "未命名"),
            genre=data.get("genre", "未知"),
            description=data.get("description", ""),
            book_id=data.get("id"),
        )
        book.created_at = data.get("created_at", datetime.now().isoformat())
        book.updated_at = data.get("updated_at", book.created_at)
        
        # 加载元信息
        book.meta = data.get("meta", {})
        
        # 加载角色（兼容旧格式和新格式，自动迁移）
        characters_dir = path / "characters"
        if characters_dir.exists():
            migrated = False
            for char_file in characters_dir.glob("*.yaml"):
                # 旧格式：characters/{name}.yaml
                char = CharacterCard.from_yaml(char_file)
                book.add_character(char)
                migrated = True
            # 新格式：characters/{name}/soul.yaml
            for char_dir in characters_dir.iterdir():
                if char_dir.is_dir():
                    soul_file = char_dir / "soul.yaml"
                    if soul_file.exists():
                        from novel_agent.memory.character_converter import load_character_from_new_format
                        char = load_character_from_new_format(char_dir)
                        if char:
                            book.add_character(char)
                            migrated = True
            # 如果有新格式目录，切换为新格式
            if migrated:
                book._character_card_format = 'new'
        
        # 加载世界
        world_file = path / "world.yaml"
        if world_file.exists():
            from novel_agent.plot.world import PlotWorld
            book.world = PlotWorld(world_file=world_file)
        
        # 章节集合（通过ChapterCollection加载）
        book._chapters_path = path / "chapters"
        book.chapters = ChapterCollection(path)
        
        book.path = path
        return book
    
    def save(self, path: Optional[Path] = None):
        """保存到 book.yaml"""
        save_path = path or getattr(self, 'path', None)
        if not save_path:
            raise ValueError("No path specified for saving")

        save_path.mkdir(parents=True, exist_ok=True)

        data = {
            "id": self.id,
            "title": self.title,
            "genre": self.genre,
            "description": self.description,
            "created_at": self.created_at,
            "updated_at": datetime.now().isoformat(),
        }

        with open(save_path / "book.yaml", "w", encoding="utf-8") as f:
            yaml.dump(data, f, allow_unicode=True, default_flow_style=False)

        # 保存角色
        if self.characters:
            chars_dir = save_path / "characters"
            chars_dir.mkdir(exist_ok=True)

            # 新格式：characters/{name}/soul.yaml + memory.yaml + relationships/
            if getattr(self, '_character_card_format', 'legacy') == 'new':
                from novel_agent.memory.character_converter import convert_character_to_new_format
                for char in self.characters.values():
                    char_dir = chars_dir / char.name
                    convert_character_to_new_format(char, char_dir)
            else:
                # 旧格式：characters/{name}.yaml
                for char in self.characters.values():
                    char.to_yaml(chars_dir / f"{char.name}.yaml")

        # 保存世界
        if self.world:
            self.world.save()

        # 初始化章节集合路径并保存
        self._chapters_path = save_path / "chapters"
        self.chapters.book_path = save_path
        self.chapters.save_all()

        self.path = save_path
    
    def add_character(self, character: CharacterCard):
        """添加角色"""
        self.characters[character.name] = character
        if character.name not in self.character_memories:
            self.character_memories[character.name] = CharacterMemory(character.name)
    
    def get_character(self, name: str) -> Optional[CharacterCard]:
        """获取角色"""
        return self.characters.get(name)
    
    def init_world(self, start_time: str = "第1天"):
        """初始化世界"""
        world_file = self.path / "world.yaml" if self.path else None
        self.world = PlotWorld(world_file=world_file)
        self.world.current_time = start_time
    
    def set_provider(self, provider: BaseProvider):
        """设置 LLM Provider"""
        self._provider = provider
    
    def get_engine(self) -> Optional[PlotEngine]:
        """获取剧情引擎（如果已初始化）"""
        return self._engine
    
    def init_engine(self, provider: BaseProvider):
        """初始化剧情引擎"""
        if not self.world:
            self.init_world()
        
        self._provider = provider
        self._engine = PlotEngine(
            world=self.world,
            provider=provider,
            project_dir=getattr(self, 'path', None),
        )
        
        # 添加所有角色到引擎
        for name, char in self.characters.items():
            mem = self.character_memories.get(name)
            if mem:
                self._engine.add_character(char, mem)
    
    def run_scene(
        self,
        scene_description: str,
        max_turns: int = 5,
        provider: Optional[BaseProvider] = None,
    ) -> SceneResult:
        """运行场景"""
        if not self._engine:
            if not provider:
                raise ValueError("Engine not initialized, need provider")
            self.init_engine(provider)
        
        result = self._engine.run_scene(scene_description, max_turns=max_turns)
        self.scenes.append(result)
        return result
    
    def write_chapter(
        self,
        chapter_title: str,
        chapter_overview: str,
        character_name: str,
        writing_style: str = "",
        provider: Optional[BaseProvider] = None,
    ) -> Chapter:
        """写章节"""
        if not provider:
            provider = self._provider
        if not provider:
            raise ValueError("No provider specified")
        
        from novel_agent.chapter.writer import ChapterWriter
        
        char = self.get_character(character_name)
        if not char:
            raise ValueError(f"Character not found: {character_name}")
        
        mem = self.character_memories.get(character_name)
        world_state = WorldState()
        if self.world:
            world_state.meta = {
                "title": self.title,
                "genre": self.genre,
                "timeline": self.world.current_time,
            }
        
        writer = ChapterWriter(
            character=char,
            memory=mem or CharacterMemory(character_name),
            world=world_state,
            provider=provider,
            output_dir=getattr(self, 'path', Path("/tmp")) / "chapters",
        )
        
        content = writer.write_chapter(
            chapter_title=chapter_title,
            chapter_overview=chapter_overview,
            writing_style=writing_style,
        )
        
        from novel_agent.memory.extractor import MemoryExtractor
        extractor = MemoryExtractor(provider)
        new_memories = extractor.extract(char, content, chapter_title, mem)
        
        if mem and new_memories:
            for m in new_memories:
                mem.add_block(m)
        
        # 创建带版本的章节
        chapter = Chapter.create(
            title=chapter_title,
            chapter_number=len(self.chapters.list_chapters()) + 1,
            overview=chapter_overview,
            point_of_view=character_name,
        )
        chapter.add_version(content, summary="初稿")
        
        self.chapters.add(chapter)
        self.chapters.save_all()
        return chapter
    
    def list_characters(self) -> list[str]:
        """列出所有角色名"""
        return list(self.characters.keys())
    
    def get_info(self) -> dict:
        """获取书本信息"""
        chapter_list = self.chapters.list_chapters()
        return {
            "id": self.id,
            "title": self.title,
            "genre": self.genre,
            "description": self.description,
            "characters_count": len(self.characters),
            "chapters_count": len(chapter_list),
            "scenes_count": len(self.scenes),
            "created_at": self.created_at,
            "updated_at": self.updated_at,
        }
    
    def get_chapter(self, chapter_id: str):
        """获取章节"""
        return self.chapters.get(chapter_id)
    
    def list_chapters(self) -> list[dict]:
        """列出所有章节"""
        return self.chapters.list_chapters()
    
    def switch_chapter_version(self, chapter_id: str, version_number: int) -> str:
        """切换到指定版本，返回该版本正文"""
        chapter = self.chapters.get(chapter_id)
        if not chapter:
            raise ValueError(f"Chapter not found: {chapter_id}")
        
        content = chapter.get_content_at_version(version_number)
        if content is None:
            raise ValueError(f"Version {version_number} not found in chapter {chapter_id}")
        
        return content

    def set_character_card_format(self, fmt: str = "new"):
        """切换角色卡格式

        Args:
            fmt: "legacy"（单yaml）或 "new"（三文件soul+memory+relationships）
        """
        if fmt not in ("legacy", "new"):
            raise ValueError(f"Unknown format: {fmt}")
        self._character_card_format = fmt