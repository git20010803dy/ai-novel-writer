"""角色卡和角色记忆管理"""

from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional
import yaml


@dataclass
class Relationship:
    """角色关系"""
    target: str
    type: str  # 朋友/恋人/敌人/家人
    status: str  # 陌生/认识/熟悉/亲密/疏远
    history: str = ""


@dataclass
class CharacterState:
    """角色当前状态"""
    location: str = "未知"
    mood: str = "未知"
    goal: str = "未知"
    recent_events: list[str] = field(default_factory=list)


@dataclass
class CoreTrait:
    """角色核心特质"""
    trait: str
    example: str


@dataclass
class CharacterCard:
    """角色卡"""
    name: str
    role: str  # 主角/配角/反派/路人
    
    # 基础设定
    age: str = "?"
    gender: str = "?"
    appearance: str = ""
    personality: str = ""
    background: str = ""
    
    # 语言风格
    speech_style: str = ""
    vocabulary: str = ""
    sentence_patterns: str = ""
    dialogue_examples: list[str] = field(default_factory=list)
    
    # 关系
    relationships: list[Relationship] = field(default_factory=list)
    
    # 当前状态
    state: CharacterState = field(default_factory=CharacterState)
    
    # 核心特质
    core_traits: list[CoreTrait] = field(default_factory=list)

    # 新三要素扩展字段（soul层）
    habits: str = ""       # 行为习惯
    mannerisms: str = ""   # 小动作/无意识习惯
    interests: str = ""     # 兴趣爱好

    @classmethod
    def from_yaml(cls, path: Path) -> "CharacterCard":
        """从 YAML 文件加载"""
        with open(path, "r", encoding="utf-8") as f:
            data = yaml.safe_load(f)
        return cls.from_dict(data)
    
    def to_yaml(self, path: Path):
        """保存到 YAML 文件"""
        with open(path, "w", encoding="utf-8") as f:
            yaml.dump(self.to_dict(), f, allow_unicode=True, default_flow_style=False)
    
    @classmethod
    def from_dict(cls, data: dict) -> "CharacterCard":
        """从字典创建"""
        state_data = data.get("state", {})
        state = CharacterState(
            location=state_data.get("location", "未知"),
            mood=state_data.get("mood", "未知"),
            goal=state_data.get("goal", "未知"),
            recent_events=state_data.get("recent_events", []),
        )
        
        relationships = []
        for rel in data.get("relationships", []):
            relationships.append(Relationship(
                target=rel.get("target", ""),
                type=rel.get("type", ""),
                status=rel.get("status", ""),
                history=rel.get("history", ""),
            ))
        
        core_traits = []
        for trait in data.get("core_traits", []):
            core_traits.append(CoreTrait(
                trait=trait.get("trait", ""),
                example=trait.get("example", ""),
            ))

        return cls(
            name=data.get("name", ""),
            role=data.get("role", ""),
            age=data.get("base", {}).get("age", "?"),
            gender=data.get("base", {}).get("gender", "?"),
            appearance=data.get("base", {}).get("appearance", ""),
            personality=data.get("base", {}).get("personality", ""),
            background=data.get("base", {}).get("background", ""),
            speech_style=data.get("speech", {}).get("style", ""),
            vocabulary=data.get("speech", {}).get("vocabulary", ""),
            sentence_patterns=data.get("speech", {}).get("sentence_patterns", ""),
            dialogue_examples=data.get("speech", {}).get("dialogue_examples", []),
            relationships=relationships,
            state=state,
            core_traits=core_traits,
            # 新三要素字段（兼容旧格式）
            habits=data.get("habits", ""),
            mannerisms=data.get("mannerisms", ""),
            interests=data.get("interests", ""),
        )
    
    def to_dict(self) -> dict:
        """转换为字典"""
        return {
            "name": self.name,
            "role": self.role,
            "base": {
                "age": self.age,
                "gender": self.gender,
                "appearance": self.appearance,
                "personality": self.personality,
                "background": self.background,
            },
            "speech": {
                "style": self.speech_style,
                "vocabulary": self.vocabulary,
                "sentence_patterns": self.sentence_patterns,
                "dialogue_examples": self.dialogue_examples,
            },
            "relationships": [
                {
                    "target": rel.target,
                    "type": rel.type,
                    "status": rel.status,
                    "history": rel.history,
                }
                for rel in self.relationships
            ],
            "state": {
                "location": self.state.location,
                "mood": self.state.mood,
                "goal": self.state.goal,
                "recent_events": self.state.recent_events,
            },
            "core_traits": [
                {"trait": t.trait, "example": t.example}
                for t in self.core_traits
            ],
            # 新三要素字段
            "habits": self.habits,
            "mannerisms": self.mannerisms,
            "interests": self.interests,
        }


class CharacterMemory:
    """角色记忆"""
    
    def __init__(self, character_name: str, memory_file: Optional[Path] = None):
        self.character_name = character_name
        self.memory_file = memory_file
        self.blocks: list[MemoryBlock] = []
        
        if memory_file and memory_file.exists():
            self.load()
    
    def load(self):
        """加载记忆文件"""
        if not self.memory_file or not self.memory_file.exists():
            return
        
        content = self.memory_file.read_text(encoding="utf-8")
        self.blocks = self._parse_blocks(content)
    
    def save(self):
        """保存记忆文件"""
        if not self.memory_file:
            return
        
        self.memory_file.parent.mkdir(parents=True, exist_ok=True)
        content = self._serialize_blocks()
        self.memory_file.write_text(content, encoding="utf-8")
    
    def add_block(self, block: "MemoryBlock"):
        """添加记忆块"""
        self.blocks.append(block)
    
    def _parse_blocks(self, content: str) -> list["MemoryBlock"]:
        """解析记忆块"""
        import re
        
        blocks = []
        pattern = r'<memory id="([^"]+)" date="([^"]+)" chapter="([^"]+)">(.*?)</memory>'
        
        for match in re.finditer(pattern, content, re.DOTALL):
            block_id = match.group(1)
            date = match.group(2)
            chapter = match.group(3)
            body = match.group(4).strip()
            
            blocks.append(MemoryBlock(
                id=block_id,
                date=date,
                chapter=chapter,
                content=body,
            ))
        
        return blocks
    
    def _serialize_blocks(self) -> str:
        """序列化记忆块"""
        lines = [f"# {self.character_name}-memories.md", ""]
        
        for block in self.blocks:
            lines.append(f'<memory id="{block.id}" date="{block.date}" chapter="{block.chapter}">')
            lines.append("## 提取的记忆")
            lines.append(block.content)
            lines.append("</memory>")
            lines.append("")
        
        return "\n".join(lines)
    
    def get_all_content(self) -> str:
        """获取所有记忆内容"""
        return "\n\n".join(block.content for block in self.blocks)


@dataclass
class MemoryBlock:
    """记忆块"""
    id: str
    date: str
    chapter: str
    content: str
