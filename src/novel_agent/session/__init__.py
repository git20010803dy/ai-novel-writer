"""会话模块

提供多轮交互式创作会话功能，支持：
- 从用户输入中提取并丰富小说设定（角色、事件、世界设定）
- 提取项确认机制（用户主动确认后再更新）
- 完整的消息历史持久化
- 可插拔的提取器（未来可添加角色对话模式）

核心类：
- Session: 会话数据模型
- SessionManager: 会话生命周期管理
- SessionOrchestrator: 会话逻辑编排
- ContentExtractor: 提取器协议

使用示例：
```python
from novel_agent.session import SessionManager, SessionMode

manager = SessionManager(book=book, provider=provider)

# 创建会话
session = manager.create_session(mode=SessionMode.ENRICH)

# 获取编排器
orch = manager.get_orchestrator(session.id)

# 处理用户输入
result = orch.process("帮我创建一个角色，沈墨白，女，22岁")

# 显示待确认项
for item in result.pending_items:
    print(f"{item.name}: {item.summary}")

# 确认
result = orch.confirm([item.id for item in result.pending_items])
```
"""

from novel_agent.session.models import (
    Session,
    Message,
    SessionContext,
    ExtractedItem,
    SessionMode,
    ItemType,
    ItemAction,
    ItemStatus,
)
from novel_agent.session.enricher import ContentExtractor, EnrichmentExtractor
from novel_agent.session.roleplay import RoleplayExtractor
from novel_agent.session.branch_manager import BranchManager
from novel_agent.session.vector_store import VectorStore
from novel_agent.session.router import SessionOrchestrator, SessionManager

__all__ = [
    # 数据模型
    "Session",
    "Message",
    "SessionContext",
    "ExtractedItem",
    "SessionMode",
    "ItemType",
    "ItemAction",
    "ItemStatus",
    # 提取器
    "ContentExtractor",
    "EnrichmentExtractor",
    "RoleplayExtractor",
    # 分支管理器
    "BranchManager",
    # 向量存储
    "VectorStore",
    # 编排器
    "SessionOrchestrator",
    "SessionManager",
]
