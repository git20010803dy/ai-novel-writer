"""剧情世界 - 多角色共享的世界状态"""

from dataclasses import dataclass, field
from typing import Optional
from pathlib import Path
import yaml


@dataclass
class Location:
    """地点"""
    id: str
    name: str
    description: str
    characters_present: list[str] = field(default_factory=list)


@dataclass
class PlotEvent:
    """剧情事件"""
    id: str
    timestamp: str  # 故事内时间
    description: str
    participants: list[str] = field(default_factory=list)
    outcome: str = ""


class PlotWorld:
    """
    剧情世界
    
    管理所有角色共享的世界状态：
    - 地点
    - 时间
    - 事件
    - 角色位置
    """
    
    def __init__(self, world_file: Optional[Path] = None):
        self.world_file = world_file
        self.locations: dict[str, Location] = {}
        self.events: list[PlotEvent] = []
        self.current_time: str = "第1天"
        self.timeline_position: int = 0
        
        if world_file and world_file.exists():
            self.load()
    
    def load(self):
        """加载世界文件"""
        if not self.world_file or not self.world_file.exists():
            return
        
        with open(self.world_file, "r", encoding="utf-8") as f:
            data = yaml.safe_load(f) or {}
        
        # 加载地点
        self.locations = {}
        for loc_data in data.get("locations", []):
            loc = Location(
                id=loc_data.get("id", ""),
                name=loc_data.get("name", ""),
                description=loc_data.get("description", ""),
                characters_present=loc_data.get("characters_present", []),
            )
            self.locations[loc.id] = loc
        
        # 加载事件
        self.events = []
        for event_data in data.get("events", []):
            event = PlotEvent(
                id=event_data.get("id", ""),
                timestamp=event_data.get("timestamp", ""),
                description=event_data.get("description", ""),
                participants=event_data.get("participants", []),
                outcome=event_data.get("outcome", ""),
            )
            self.events.append(event)
        
        self.current_time = data.get("current_time", "第1天")
        self.timeline_position = data.get("timeline_position", 0)
    
    def save(self):
        """保存世界文件"""
        if not self.world_file:
            return
        
        self.world_file.parent.mkdir(parents=True, exist_ok=True)
        
        data = {
            "locations": [
                {
                    "id": loc.id,
                    "name": loc.name,
                    "description": loc.description,
                    "characters_present": loc.characters_present,
                }
                for loc in self.locations.values()
            ],
            "events": [
                {
                    "id": e.id,
                    "timestamp": e.timestamp,
                    "description": e.description,
                    "participants": e.participants,
                    "outcome": e.outcome,
                }
                for e in self.events
            ],
            "current_time": self.current_time,
            "timeline_position": self.timeline_position,
        }
        
        with open(self.world_file, "w", encoding="utf-8") as f:
            yaml.dump(data, f, allow_unicode=True, default_flow_style=False)
    
    def add_location(self, location: Location):
        """添加地点"""
        self.locations[location.id] = location
    
    def move_character(self, character_id: str, location_id: str):
        """
        移动角色到地点
        
        Args:
            character_id: 角色 ID
            location_id: 地点 ID
        """
        # 从所有地点移除
        for loc in self.locations.values():
            if character_id in loc.characters_present:
                loc.characters_present.remove(character_id)
        
        # 添加到新地点
        if location_id in self.locations:
            loc = self.locations[location_id]
            if character_id not in loc.characters_present:
                loc.characters_present.append(character_id)
    
    def add_event(self, event: PlotEvent):
        """添加事件"""
        self.events.append(event)
        self.timeline_position += 1
    
    def get_characters_at_location(self, location_id: str) -> list[str]:
        """获取地点上的角色"""
        if location_id in self.locations:
            return list(self.locations[location_id].characters_present)
        return []
    
    def get_recent_events(self, limit: int = 10) -> list[PlotEvent]:
        """获取最近的事件"""
        return self.events[-limit:]
    
    def advance_time(self, new_time: str):
        """推进时间"""
        self.current_time = new_time
    
    def generate_world_events(self, turn: int, characters_present: list[str]) -> list["WorldEvent"]:
        """
        生成世界事件（环境变化）
        
        基于当前回合和环境状态，生成自然发生的世界事件。
        这些事件不是角色行动，而是环境本身的变化。
        
        Args:
            turn: 当前回合数
            characters_present: 当前场景中的角色
            
        Returns:
            世界事件列表
        """
        events = []
        
        # 每隔一段时间推进时间（每4个回合 = 1个时间单位）
        if turn > 0 and turn % 4 == 0:
            events.append(WorldEvent(
                event_type="time_change",
                description=self._get_time_progression(),
                characters_involved=[],
            ))
        
        # 基于位置和角色数量生成事件
        for loc in self.locations.values():
            chars_in_loc = [c for c in characters_present if c in loc.characters_present]
            if len(chars_in_loc) >= 2:
                # 多人场景可能发生"外部打扰"
                if turn > 0 and turn % 3 == 0:
                    events.append(WorldEvent(
                        event_type="environment",
                        description=f"客栈外传来一阵喧嚣声。",
                        characters_involved=[],
                    ))
        
        return events
    
    def _get_time_progression(self) -> str:
        """获取时间推进描述"""
        progressions = [
            ("第1天", "入夜时分"),
            ("入夜时分", "深夜"),
            ("深夜", "凌晨"),
            ("凌晨", "黎明"),
            ("黎明", "清晨"),
            ("清晨", "上午"),
            ("上午", "正午"),
            ("正午", "下午"),
            ("下午", "傍晚时分"),
            ("傍晚时分", "第1天"),
        ]
        
        for current, next_time in progressions:
            if self.current_time == current:
                return next_time
        
        return self.current_time


@dataclass
class WorldEvent:
    """
    世界事件 - 非角色驱动的环境变化
    
    区别于 PlotEvent（角色行动产生的事件），
    WorldEvent 是环境自己发生的变化。
    """
    event_type: str  # "time_change", "weather", "environment", "object"
    description: str
    characters_involved: list[str] = field(default_factory=list)
