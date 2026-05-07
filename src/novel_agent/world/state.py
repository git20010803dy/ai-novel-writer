"""世界状态管理"""

from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional
import yaml
from datetime import datetime


@dataclass
class Scene:
    """场景"""
    id: str
    name: str
    location: str
    description: str
    characters: list[str] = field(default_factory=list)
    status: str = "活跃"  # 活跃/已离开/废弃


@dataclass
class WorldEvent:
    """事件"""
    id: str
    date: str  # 故事内时间
    chapter: str
    title: str
    description: str
    participants: list[str] = field(default_factory=list)
    consequences: str = ""


@dataclass
class RelationshipEdge:
    """关系边"""
    from_char: str
    to_char: str
    type: str  # 关系类型
    strength: int = 50  # 关系强度 0-100
    history: list[dict] = field(default_factory=list)


class WorldState:
    """世界状态"""
    
    def __init__(self, world_file: Optional[Path] = None):
        self.world_file = world_file
        self.meta: dict = {}
        self.scenes: dict[str, Scene] = {}
        self.events: list[WorldEvent] = []
        self.relationships: list[RelationshipEdge] = []
        
        if world_file and world_file.exists():
            self.load()
    
    def load(self):
        """加载世界状态文件"""
        if not self.world_file or not self.world_file.exists():
            return
        
        with open(self.world_file, "r", encoding="utf-8") as f:
            data = yaml.safe_load(f)
        
        if not data:
            return
        
        # 加载 meta
        self.meta = data.get("meta", {})
        
        # 加载场景
        self.scenes = {}
        for scene_data in data.get("scenes", []):
            scene = Scene(
                id=scene_data.get("id", ""),
                name=scene_data.get("name", ""),
                location=scene_data.get("location", ""),
                description=scene_data.get("description", ""),
                characters=scene_data.get("characters", []),
                status=scene_data.get("status", "活跃"),
            )
            self.scenes[scene.id] = scene
        
        # 加载事件
        self.events = []
        for event_data in data.get("events", []):
            event = WorldEvent(
                id=event_data.get("id", ""),
                date=event_data.get("date", ""),
                chapter=event_data.get("chapter", ""),
                title=event_data.get("title", ""),
                description=event_data.get("description", ""),
                participants=event_data.get("participants", []),
                consequences=event_data.get("consequences", ""),
            )
            self.events.append(event)
        
        # 加载关系
        self.relationships = []
        for rel_data in data.get("relationships", []):
            rel = RelationshipEdge(
                from_char=rel_data.get("from", ""),
                to_char=rel_data.get("to", ""),
                type=rel_data.get("type", ""),
                strength=rel_data.get("strength", 50),
                history=rel_data.get("history", []),
            )
            self.relationships.append(rel)
    
    def save(self):
        """保存世界状态文件"""
        if not self.world_file:
            return
        
        self.world_file.parent.mkdir(parents=True, exist_ok=True)
        
        data = {
            "meta": self.meta,
            "scenes": [
                {
                    "id": s.id,
                    "name": s.name,
                    "location": s.location,
                    "description": s.description,
                    "characters": s.characters,
                    "status": s.status,
                }
                for s in self.scenes.values()
            ],
            "events": [
                {
                    "id": e.id,
                    "date": e.date,
                    "chapter": e.chapter,
                    "title": e.title,
                    "description": e.description,
                    "participants": e.participants,
                    "consequences": e.consequences,
                }
                for e in self.events
            ],
            "relationships": [
                {
                    "from": r.from_char,
                    "to": r.to_char,
                    "type": r.type,
                    "strength": r.strength,
                    "history": r.history,
                }
                for r in self.relationships
            ],
        }
        
        with open(self.world_file, "w", encoding="utf-8") as f:
            yaml.dump(data, f, allow_unicode=True, default_flow_style=False)
    
    def add_scene(self, scene: Scene):
        """添加场景"""
        self.scenes[scene.id] = scene
    
    def add_event(self, event: WorldEvent):
        """添加事件"""
        self.events.append(event)
    
    def update_relationship(
        self,
        from_char: str,
        to_char: str,
        rel_type: str,
        delta_strength: int,
        event: str,
        chapter: str,
    ):
        """更新关系"""
        # 查找现有关系
        existing = None
        for rel in self.relationships:
            if rel.from_char == from_char and rel.to_char == to_char:
                existing = rel
                break
        
        if existing:
            existing.strength = max(0, min(100, existing.strength + delta_strength))
            existing.history.append({
                "event": event,
                "chapter": chapter,
                "timestamp": datetime.now().isoformat(),
            })
        else:
            new_rel = RelationshipEdge(
                from_char=from_char,
                to_char=to_char,
                type=rel_type,
                strength=50 + delta_strength,
                history=[{
                    "event": event,
                    "chapter": chapter,
                    "timestamp": datetime.now().isoformat(),
                }],
            )
            self.relationships.append(new_rel)
