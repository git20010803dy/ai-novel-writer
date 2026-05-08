"""角色对话提取器 - 参考 SillyTavern 的角色扮演系统"""

from pathlib import Path
from typing import TYPE_CHECKING

from novel_agent.models.provider import BaseProvider, ChatMessage
from novel_agent.session.enricher import ContentExtractor, ExtractionResult
from novel_agent.session.models import SessionContext, ExtractedItem

if TYPE_CHECKING:
    from novel_agent.book import Book
    from novel_agent.session.branch_manager import BranchManager


class RoleplayExtractor(ContentExtractor):
    """
    角色对话提取器（参考 SillyTavern）

    与 EnrichmentExtractor 的区别：
    - 不提取结构化字段
    - 直接生成角色扮演回复
    - 支持注入对话记忆（Branch）
    """

    def __init__(
        self,
        provider: BaseProvider,
        book: "Book",
        branch_manager: "BranchManager",
    ):
        self.provider = provider
        self.book = book
        self.branch_manager = branch_manager

    def extract(
        self,
        user_input: str,
        context: SessionContext,
        session_history: list[dict],
    ) -> ExtractionResult:
        """
        生成角色扮演回复

        Args:
            user_input: 用户输入
            context: 会话上下文
            session_history: 对话历史（最近的消息）

        Returns:
            ExtractionResult: 包含角色回复
        """
        # 构建角色信息（CharacterCard + 分支记忆）
        char_infos = self._build_char_infos()

        # 构建对话历史
        history_text = self._build_history_text(session_history)

        # 构建提示词
        prompt = self._build_prompt(user_input, char_infos, history_text)

        # 调用 LLM
        messages = [
            ChatMessage(role="system", content=self._get_system_prompt()),
            ChatMessage(role="user", content=prompt),
        ]
        response = self.provider.chat(messages, temperature=0.8)

        return ExtractionResult(
            items=[],  # 不提取结构化字段
            response=response.content,
            needs_confirm=False,
            context_update={},
        )

    def _build_char_infos(self) -> list[str]:
        """构建角色信息列表（CharacterCard + 分支记忆）"""
        char_infos = []
        for name in self.book.list_characters():
            cc = self.book.get_character(name)
            if not cc:
                continue

            info_parts = [f"【{cc.name}】{cc.role}。{cc.personality}"]

            if cc.appearance:
                info_parts.append(f"外貌：{cc.appearance}")
            if cc.background:
                info_parts.append(f"背景：{cc.background}")

            # 说话方式
            if cc.speech_style:
                info_parts.append(f"说话方式：{cc.speech_style}")

            # 注入分支记忆
            memories = self.branch_manager.get_all_memories(cc.name)
            if memories:
                info_parts.append(f"\n## 对话记忆\n{memories}")

            char_infos.append("\n".join(info_parts))

        return char_infos

    def _build_history_text(self, session_history: list[dict]) -> str:
        """构建对话历史文本"""
        if not session_history:
            return "（暂无历史对话）"

        lines = []
        for msg in session_history[-6:]:  # 最近6轮
            role = "用户" if msg.get("role") == "user" else msg.get(
                "char_name", "角色"
            )
            content = msg.get("content", "")
            lines.append(f"{role}：{content[:300]}")

        return "\n".join(lines)

    def _build_prompt(
        self, user_input: str, char_infos: list[str], history_text: str
    ) -> str:
        """构建提示词"""
        if not char_infos:
            return f"用户：{user_input}\n\n请直接回复用户。"

        char_text = "\n---\n".join(char_infos)

        # 判断问题类型，调整回复策略
        q = user_input.strip()
        is_description = any(
            kw in q
            for kw in [
                "什么样子",
                "外貌",
                "外观",
                "长相",
                "在做",
                "正在",
                "场景",
                "描述",
            ]
        )

        if is_description:
            # 描述性问题 → 输出叙事性描写
            return f"""# 场景描述任务

## 角色设定
{char_text}

## 对话历史
{history_text}

## 用户要求
"{user_input}"

请用一段生动的叙事性文字描述场景中人物的外貌、动作、神态。
只输出描写，不要输出"他说"或"她想"这类叙述者语言。"""
        else:
            # 对话性问题 → 输出角色台词和动作
            return f"""# 角色扮演继续

## 角色设定
{char_text}

## 对话历史
{history_text}

## 用户输入
{user_input}

请根据角色设定和对话历史继续对话。
- 优先输出角色台词，格式如：（动作）"台词"
- 如果用户要求描述场景，也可以用叙事性文字描写人物动作、神态
- 不要输出"他说"、"她想"等叙述者语言
- 严格使用角色的语言风格和行为方式"""

    def _get_system_prompt(self) -> str:
        """获取系统提示"""
        return """你是一个角色扮演助手。用户正在与一个或多个角色进行对话。
请严格按照角色设定回复，使用角色的语言风格、行为方式和性格特点。
如果用户要求描述场景，可以用叙事性文字描写。
不要生成用户角色的对话。"""

    def confirm(self, item: ExtractedItem, context: SessionContext) -> bool:
        """RoleplayExtractor 不需要 confirm（只生成回复）"""
        return False
