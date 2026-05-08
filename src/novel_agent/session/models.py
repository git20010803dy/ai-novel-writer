"""会话数据模型"""

import uuid
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from pathlib import Path
from typing import Optional
import yaml


class SessionMode(str, Enum):
    """会话模式"""
    ENRICH = "enrich"      # 丰富设定模式
    ROLEPLAY = "roleplay"  # 角色对话模式
    FREE = "free"          # 自由对话模式


class ItemType(str, Enum):
    """提取项类型"""
    CHARACTER = "character"
    EVENT = "event"
    WORLD_SETTING = "world_setting"
    RELATIONSHIP = "relationship"
    LOCATION = "location"  # 地点/场所
    OBJECT = "object"     # 物品/道具
    FACTION = "faction"    # 组织/势力


class ItemAction(str, Enum):
    """操作类型"""
    CREATE = "create"
    UPDATE = "update"
    DELETE = "delete"


class ItemStatus(str, Enum):
    """确认状态"""
    PENDING = "pending"     # 待确认
    CONFIRMED = "confirmed" # 已确认
    REJECTED = "rejected"   # 已拒绝


@dataclass
class ExtractedItem:
    """提取的单个项目"""
    id: str = field(default_factory=lambda: str(uuid.uuid4())[:8])
    type: ItemType = ItemType.CHARACTER
    action: ItemAction = ItemAction.CREATE
    name: str = ""
    data: dict = field(default_factory=dict)  # 完整数据
    summary: str = ""  # 摘要描述
    changes: dict = field(default_factory=dict)  # 变更详情（用于update）
    status: ItemStatus = ItemStatus.PENDING
    reason: str = ""  # 为什么建议这个操作

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "type": self.type.value,
            "action": self.action.value,
            "name": self.name,
            "data": self.data,
            "summary": self.summary,
            "changes": self.changes,
            "status": self.status.value,
            "reason": self.reason,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "ExtractedItem":
        return cls(
            id=data["id"],
            type=ItemType(data["type"]),
            action=ItemAction(data["action"]),
            name=data.get("name", ""),
            data=data.get("data", {}),
            summary=data.get("summary", ""),
            changes=data.get("changes", {}),
            status=ItemStatus(data.get("status", "pending")),
            reason=data.get("reason", ""),
        )


@dataclass
class Message:
    """单条消息"""
    role: str  # "user" | "assistant" | "system"
    content: str
    timestamp: str = field(default_factory=lambda: datetime.now().isoformat())
    extracted_items: list[dict] = field(default_factory=list)  # 本次提取的items

    def to_dict(self) -> dict:
        return {
            "role": self.role,
            "content": self.content,
            "timestamp": self.timestamp,
            "extracted_items": self.extracted_items,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "Message":
        return cls(
            role=data["role"],
            content=data["content"],
            timestamp=data.get("timestamp", datetime.now().isoformat()),
            extracted_items=data.get("extracted_items", []),
        )


@dataclass
class RoleplayConfig:
    """
    角色对话配置（参考 SillyTavern CharMemory）

    对话流程：
    - 0 ~ max_history 条：纯上下文，1次LLM调用
    - 满 max_history 条时：压缩历史 → 提取关键事件 → 写入分支md → 清空历史，保留最近 keep_recent 条
    """
    max_history: int = 20       # 触发压缩的对话轮数（可配置）
    keep_recent: int = 2        # 压缩后保留最近几条（可配置）


@dataclass
class SessionContext:
    """会话上下文 - 支撑当前会话的工作状态"""
    # 模式
    mode: SessionMode = SessionMode.ENRICH

    # 目标信息
    target_type: str = ""  # "character" | "event" | ""
    target_id: str = ""    # 当前操作的target ID

    # 当前选中角色（ROLEPLAY 模式使用）
    selected_character: str = ""

    # ROLEPLAY 模式配置
    roleplay_config: RoleplayConfig = field(default_factory=RoleplayConfig)

    # 对话轮数计数器（每次 user+assistant = 1轮）
    # 满 roleplay_config.max_history 时触发压缩
    roleplay_message_count: int = 0

    # 当前会话已收集的信息（用于指代消解）
    referenced_names: list[str] = field(default_factory=list)

    # 待确认项
    pending_items: list[ExtractedItem] = field(default_factory=list)

    # 最近提及的角色（用于"他/她"消解）
    recent_characters: list[dict] = field(default_factory=list)

    def add_pending(self, item: ExtractedItem):
        """添加待确认项"""
        self.pending_items.append(item)

    def confirm_item(self, item_id: str) -> Optional[ExtractedItem]:
        """确认某项"""
        for item in self.pending_items:
            if item.id == item_id:
                item.status = ItemStatus.CONFIRMED
                return item
        return None

    def reject_item(self, item_id: str) -> Optional[ExtractedItem]:
        """拒绝某项"""
        for item in self.pending_items:
            if item.id == item_id:
                item.status = ItemStatus.REJECTED
                return item
        return None

    def get_pending(self) -> list[ExtractedItem]:
        """获取所有待确认项"""
        return [i for i in self.pending_items if i.status == ItemStatus.PENDING]

    def clear_resolved(self):
        """清除已确认/已拒绝的项"""
        self.pending_items = [i for i in self.pending_items if i.status == ItemStatus.PENDING]

    def to_dict(self) -> dict:
        return {
            "mode": self.mode.value,
            "target_type": self.target_type,
            "target_id": self.target_id,
            "selected_character": self.selected_character,
            "roleplay_config": {
                "max_history": self.roleplay_config.max_history,
                "keep_recent": self.roleplay_config.keep_recent,
            },
            "roleplay_message_count": self.roleplay_message_count,
            "referenced_names": self.referenced_names,
            "pending_items": [i.to_dict() for i in self.pending_items],
            "recent_characters": self.recent_characters,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "SessionContext":
        ctx = cls()
        ctx.mode = SessionMode(data.get("mode", "enrich"))
        ctx.target_type = data.get("target_type", "")
        ctx.target_id = data.get("target_id", "")
        ctx.selected_character = data.get("selected_character", "")
        ctx.referenced_names = data.get("referenced_names", [])
        ctx.recent_characters = data.get("recent_characters", [])
        # ROLEPLAY 配置
        rp_cfg = data.get("roleplay_config", {})
        ctx.roleplay_config = RoleplayConfig(
            max_history=rp_cfg.get("max_history", 20),
            keep_recent=rp_cfg.get("keep_recent", 2),
        )
        ctx.roleplay_message_count = data.get("roleplay_message_count", 0)
        return ctx


@dataclass
class Session:
    """一次创作会话"""
    id: str = field(default_factory=lambda: str(uuid.uuid4())[:8])
    book_id: str = ""
    created_at: str = field(default_factory=lambda: datetime.now().isoformat())
    updated_at: str = field(default_factory=lambda: datetime.now().isoformat())
    state: str = "active"  # active, paused, completed

    # 元信息
    title: str = ""
    mode: SessionMode = SessionMode.ENRICH
    model: str = ""  # 使用的模型
    temperature: float = 0.7

    # 数据
    messages: list[Message] = field(default_factory=list)
    context: SessionContext = field(default_factory=SessionContext)

    def add_message(self, role: str, content: str, extracted_items: list[dict] = None):
        """添加消息"""
        msg = Message(
            role=role,
            content=content,
            extracted_items=extracted_items or [],
        )
        self.messages.append(msg)
        self.updated_at = datetime.now().isoformat()

    def get_history(self) -> list[dict]:
        """获取消息历史（用于LLM上下文）"""
        return [m.to_dict() for m in self.messages]

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "book_id": self.book_id,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
            "state": self.state,
            "title": self.title,
            "mode": self.mode.value,
            "model": self.model,
            "temperature": self.temperature,
            "messages": [m.to_dict() for m in self.messages],
            "context": self.context.to_dict(),
        }

    @classmethod
    def from_dict(cls, data: dict) -> "Session":
        session = cls(
            id=data["id"],
            book_id=data.get("book_id", ""),
            created_at=data.get("created_at", datetime.now().isoformat()),
            updated_at=data.get("updated_at", datetime.now().isoformat()),
            state=data.get("state", "active"),
            title=data.get("title", ""),
            mode=SessionMode(data.get("mode", "enrich")),
            model=data.get("model", ""),
            temperature=data.get("temperature", 0.7),
        )
        session.messages = [Message.from_dict(m) for m in data.get("messages", [])]
        session.context = SessionContext.from_dict(data.get("context", {}))
        return session

    def save(self, base_path: Path):
        """保存会话"""
        sessions_dir = base_path / "sessions"
        sessions_dir.mkdir(parents=True, exist_ok=True)

        # 保存元数据
        meta_file = sessions_dir / f"session_{self.id}.yaml"
        with open(meta_file, "w", encoding="utf-8") as f:
            yaml.dump(self.to_dict(), f, allow_unicode=True, default_flow_style=False)

    @classmethod
    def load(cls, base_path: Path, session_id: str) -> "Session":
        """加载会话"""
        meta_file = base_path / "sessions" / f"session_{session_id}.yaml"
        if not meta_file.exists():
            raise FileNotFoundError(f"Session not found: {session_id}")

        with open(meta_file, "r", encoding="utf-8") as f:
            data = yaml.safe_load(f)

        return cls.from_dict(data)

    @classmethod
    def list_sessions(cls, base_path: Path) -> list[dict]:
        """列出某本书的所有会话"""
        sessions_dir = base_path / "sessions"
        if not sessions_dir.exists():
            return []

        sessions = []
        for f in sessions_dir.glob("session_*.yaml"):
            with open(f, "r", encoding="utf-8") as fp:
                data = yaml.safe_load(fp)
                sessions.append({
                    "id": data["id"],
                    "title": data.get("title", ""),
                    "mode": data.get("mode", "enrich"),
                    "state": data.get("state", "active"),
                    "created_at": data.get("created_at", ""),
                    "message_count": len(data.get("messages", [])),
                })
        return sorted(sessions, key=lambda x: x["created_at"], reverse=True)
