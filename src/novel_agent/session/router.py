"""会话管理器 - Session的核心编排"""

from dataclasses import dataclass
from pathlib import Path
from typing import Optional, Protocol

from novel_agent.models.provider import BaseProvider, ChatMessage
from novel_agent.session.models import Session, SessionContext, SessionMode, Message, ExtractedItem
from novel_agent.session.enricher import ExtractionResult
from novel_agent.session.enricher import ContentExtractor, EnrichmentExtractor
from novel_agent.session.branch_manager import BranchManager
from novel_agent.session.vector_store import VectorStore


@dataclass
class ProcessResult:
    """处理结果"""
    response: str  # 给用户的回复
    pending_items: list[ExtractedItem]  # 待确认项
    is_complete: bool  # 会话是否完成
    saved_items: list[dict]  # 已保存的项


class SessionOrchestrator:
    """
    会话编排器 - Session的核心逻辑

    设计原则：
    1. 不持有状态，状态在Session对象中
    2. 通过ContentExtractor协议支持不同提取策略
    3. 自动记录日志
    4. 支持多轮对话
    """

    def __init__(
        self,
        session: Session,
        book: "Book",
        provider: BaseProvider,
        extractor: Optional[ContentExtractor] = None,
        branch_manager: Optional[BranchManager] = None,
        vector_store: Optional[VectorStore] = None,
    ):
        self.session = session
        self.book = book
        self.provider = provider
        # 同步 session.mode → context.mode
        self.session.context.mode = session.mode
        # 向量存储
        self.vector_store = vector_store
        # 分支管理器
        self.branch_manager = branch_manager or BranchManager(
            book.path, vector_store=vector_store
        )
        # 根据 mode 选择提取器
        if extractor:
            self.extractor = extractor
        elif session.mode == SessionMode.ROLEPLAY:
            from novel_agent.session.roleplay import RoleplayExtractor
            self.extractor = RoleplayExtractor(
                provider, book, self.branch_manager,
                selected_character=session.context.selected_character
            )
        else:
            self.extractor = EnrichmentExtractor(provider, book, self.branch_manager)

    def process(self, user_input: str) -> ProcessResult:
        """
        处理用户输入

        流程（ROLEPLAY 模式）：
        1. 保存用户消息
        2. 调用提取器生成回复
        3. 添加助手消息
        4. 更新对话轮数计数器
        5. 满 N 轮时触发压缩：提取关键事件 → 写入分支 → 清空历史，保留最近 K 条
        6. 保存会话
        """

        # 1. 添加用户消息
        self.session.add_message(role="user", content=user_input)

        # 2. 调用提取器
        history = self.session.get_history()[:-1]  # 不包含刚才添加的消息
        result = self.extractor.extract(user_input, self.session.context, history)

        # 3. 添加助手消息
        self.session.add_message(
            role="assistant",
            content=result.response,
            extracted_items=[i.to_dict() for i in result.items],
        )

        # 4. 将待确认项加入上下文
        for item in result.items:
            if item.status.value == "pending":
                self.session.context.add_pending(item)

        # 5. 更新上下文
        if result.context_update:
            for key, value in result.context_update.items():
                if hasattr(self.session.context, key):
                    attr = getattr(self.session.context, key)
                    if isinstance(attr, list) and isinstance(value, list):
                        attr.extend(value)
                    else:
                        setattr(self.session.context, key, value)

        # 6. ROLEPLAY 模式：更新对话轮数计数器，满 N 轮触发压缩
        if self.session.mode == SessionMode.ROLEPLAY:
            self.session.context.roleplay_message_count += 1

            cfg = self.session.context.roleplay_config
            selected_char = self.session.context.selected_character

            if (self.session.context.roleplay_message_count >= cfg.max_history
                    and selected_char
                    and hasattr(self.extractor, 'compress_and_save')):
                # 满 N 轮，触发压缩
                print(f"[压缩] 满 {cfg.max_history} 轮，开始压缩历史...")

                # 把全部历史传给压缩函数
                all_history = self.session.get_history()
                compress_result = self.extractor.compress_and_save(
                    selected_char, all_history
                )
                print(f"[压缩] 结果: {compress_result}")

                # 清空历史，只保留最近 K 条
                keep = cfg.keep_recent
                if keep > 0 and len(all_history) > keep:
                    kept_messages = all_history[-keep:]
                    from novel_agent.session.models import Message
                    self.session.messages = [
                        Message.from_dict(m) for m in kept_messages
                    ]

                # 重置计数器
                self.session.context.roleplay_message_count = 0
                print(f"[压缩] 历史已清空，保留最近 {cfg.keep_recent} 条")

        # 7. 保存会话
        self.session.save(Path(self.book.path))

        return ProcessResult(
            response=result.response,
            pending_items=[i for i in result.items if i.status.value == "pending"],
            is_complete=False,
            saved_items=[],
        )

    def confirm(self, item_ids: list[str]) -> ProcessResult:
        """
        确认指定的提取项

        Args:
            item_ids: 要确认的item ID列表

        Returns:
            ProcessResult
        """
        confirmed = []
        rejected = []

        for item_id in item_ids:
            item = self.session.context.confirm_item(item_id)
            if item:
                # 应用到书中
                if self.extractor.confirm(item, self.session.context):
                    confirmed.append(item.to_dict())

        # 更新上下文
        self.session.context.clear_resolved()

        # 重新保存
        self.session.save(Path(self.book.path))

        return ProcessResult(
            response=f"已确认 {len(confirmed)} 项更新。",
            pending_items=self.session.context.get_pending(),
            is_complete=len(self.session.context.get_pending()) == 0,
            saved_items=confirmed,
        )

    def confirm_all(self) -> ProcessResult:
        """确认所有待确认项（包含pending和confirmed，自动模式下全部保存）"""
        pending = self.session.context.get_pending()
        # 自动模式下也处理confirmed项（第一次提取默认全confirmed）
        all_items = self.session.context.pending_items
        return self.confirm([i.id for i in all_items])

    def reject(self, item_id: str) -> ProcessResult:
        """拒绝某项"""
        item = self.session.context.reject_item(item_id)

        self.session.save(Path(self.book.path))

        return ProcessResult(
            response="已拒绝该项。",
            pending_items=self.session.context.get_pending(),
            is_complete=False,
            saved_items=[],
        )

    def get_status(self) -> dict:
        """获取会话状态"""
        return {
            "session_id": self.session.id,
            "mode": self.session.mode.value,
            "state": self.session.state,
            "pending_count": len(self.session.context.get_pending()),
            "message_count": len(self.session.messages),
            "model": self.session.model,
            "temperature": self.session.temperature,
            "selected_character": self.session.context.selected_character,
        }

    def set_selected_character(self, char_name: str):
        """设置当前选中角色（ROLEPLAY 模式使用）"""
        self.session.context.selected_character = char_name
        # 如果是 ROLEPLAY 模式，更新 extractor 的 selected_character
        if hasattr(self.extractor, 'set_selected_character'):
            self.extractor.set_selected_character(char_name)
        self.session.save(Path(self.book.path))


class SessionManager:
    """
    会话管理器 - 管理所有会话的生命周期

    负责：
    1. 创建/加载/保存Session
    2. 创建SessionOrchestrator
    3. 列出会话
    """

    def __init__(self, book: "Book", provider: BaseProvider):
        self.book = book
        self.provider = provider
        self._orchestrators: dict[str, SessionOrchestrator] = {}

    def create_session(
        self,
        mode: SessionMode = SessionMode.ENRICH,
        model: str = "",
        temperature: float = 0.7,
        title: str = "",
    ) -> Session:
        """创建新会话"""
        session = Session(
            book_id=self.book.id,
            mode=mode,
            model=model or getattr(self.provider, 'model_name', None) or self.provider.name,
            temperature=temperature,
            title=title or f"会话 {datetime.now().strftime('%Y-%m-%d %H:%M')}",
            context=SessionContext(mode=mode),
        )

        session.save(Path(self.book.path))

        self._orchestrators[session.id] = SessionOrchestrator(
            session=session,
            book=self.book,
            provider=self.provider,
        )

        return session

    def get_orchestrator(self, session_id: str) -> Optional[SessionOrchestrator]:
        """获取编排器"""
        if session_id in self._orchestrators:
            return self._orchestrators[session_id]

        # 尝试加载
        try:
            session = Session.load(Path(self.book.path), session_id)
            self._orchestrators[session_id] = SessionOrchestrator(
                session=session,
                book=self.book,
                provider=self.provider,
            )
            return self._orchestrators[session_id]
        except FileNotFoundError:
            return None

    def list_sessions(self) -> list[dict]:
        """列出所有会话"""
        return Session.list_sessions(Path(self.book.path))

    def delete_session(self, session_id: str):
        """删除会话"""
        import shutil
        sessions_dir = Path(self.book.path) / "sessions"
        session_file = sessions_dir / f"session_{session_id}.yaml"
        if session_file.exists():
            session_file.unlink()
        if session_id in self._orchestrators:
            del self._orchestrators[session_id]


from datetime import datetime
