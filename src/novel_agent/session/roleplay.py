"""角色对话提取器 - 参考 SillyTavern 的角色扮演系统

特点：
- 只传选中角色的信息给 LLM
- 对话后自动提取记忆写入分支（不更新 CharacterCard 主干）
- 支持向量检索相关记忆
"""

import uuid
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
    - 只传选中角色的信息（不是所有角色）
    - 对话后自动提取记忆写入分支（不更新 CharacterCard）
    - 支持向量检索相关记忆
    """

    def __init__(
        self,
        provider: BaseProvider,
        book: "Book",
        branch_manager: "BranchManager",
        selected_character: str = "",
    ):
        self.provider = provider
        self.book = book
        self.branch_manager = branch_manager
        self.selected_character = selected_character

    def extract(
        self,
        user_input: str,
        context: SessionContext,
        session_history: list[dict],
    ) -> ExtractionResult:
        """
        生成角色对话

        流程：
        1. 确定选中角色
        2. 构建角色信息（只选中角色）
        3. 构建对话历史
        4. 构建 prompt 并调用 LLM
        5. 对话后自动提取记忆写入分支
        """
        # 获取选中角色
        selected = context.selected_character or self.selected_character
        if not selected:
            # 没有选中角色，返回错误提示
            return ExtractionResult(
                items=[],
                response="请先选择一个角色进行对话",
                needs_confirm=False,
                context_update={},
            )

        # 1. 构建角色信息
        char_info = self._build_char_info(selected)

        # 2. 构建对话历史
        history_text = self._build_history_text(session_history, selected)

        # 3. 构建 prompt
        prompt = self._build_prompt(user_input, char_info, history_text)

        # 4. 调用 LLM
        messages = [
            ChatMessage(role="system", content=self._get_system_prompt()),
            ChatMessage(role="user", content=prompt),
        ]
        response = self.provider.chat(messages, temperature=0.8)

        # 5. 对话后自动提取记忆并写入分支（不更新 CharacterCard）
        self._extract_and_save_memory(
            selected, user_input, response.content, session_history
        )

        return ExtractionResult(
            items=[],
            response=response.content,
            needs_confirm=False,
            context_update={},
        )

    def _build_char_info(self, char_name: str) -> str:
        """构建选中角色的信息"""
        cc = self.book.get_character(char_name)
        if not cc:
            return f"【{char_name}】角色信息未找到"

        info_parts = []

        # 基本信息
        info_parts.append(f"【{cc.name}】{cc.role}。{cc.personality}")

        # 外貌
        if cc.appearance:
            info_parts.append(f"外貌：{cc.appearance}")

        # 背景
        if cc.background:
            info_parts.append(f"背景：{cc.background}")

        # 说话方式
        if cc.speech_style:
            info_parts.append(f"说话方式：{cc.speech_style}")

        # 词汇和句式
        if cc.vocabulary:
            info_parts.append(f"常用词汇：{cc.vocabulary}")
        if cc.sentence_patterns:
            info_parts.append(f"常用句式：{cc.sentence_patterns}")

        # 从分支加载对话记忆（用于上下文）
        memories = self.branch_manager.get_memories_for_injection(
            char_name,
            current_situation=None,
            limit=5,
        )
        if memories:
            info_parts.append(f"\n## 对话记忆\n{memories}")

        return "\n".join(info_parts)

    def _build_history_text(
        self, session_history: list[dict], selected_char: str
    ) -> str:
        """
        构建对话历史文本

        格式：
        用户：xxx
        萨阿黛：xxx
        """
        if not session_history:
            return "（暂无历史对话）"

        lines = []
        for msg in session_history[-6:]:  # 最近6轮
            role = msg.get("role", "")
            content = msg.get("content", "")

            if role == "user":
                lines.append(f"用户：{content[:300]}")
            else:
                # 假设 assistant 消息的 char_name 字段
                char_name = msg.get("char_name", selected_char)
                lines.append(f"{char_name}：{content[:300]}")

        return "\n".join(lines)

    def _build_prompt(
        self, user_input: str, char_info: str, history_text: str
    ) -> str:
        """构建提示词"""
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
{char_info}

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
{char_info}

## 对话历史
{history_text}

## 用户输入
{user_input}

请根据角色设定和对话历史，以角色身份继续对话。
- 优先输出角色台词，格式如：（动作）"台词"
- 如果用户要求描述场景，也可以用叙事性文字描写人物动作、神态
- 不要输出"他说"、"她想"等叙述者语言
- 严格使用角色的语言风格和行为方式"""

    def _get_system_prompt(self) -> str:
        """获取系统提示"""
        return """你是一个角色扮演助手。用户正在与一个角色进行对话。
请严格按照角色设定回复，使用角色的语言风格、行为方式和性格特点。
如果用户要求描述场景，可以用叙事性文字描写。
不要生成用户角色的对话。"""

    def _extract_and_save_memory(
        self,
        char_name: str,
        user_input: str,
        ai_response: str,
        history: list[dict],
    ):
        """
        从对话中提取记忆并写入分支

        参考 SillyTavern CharMemory：
        - 从对话中提取事件和关系变化
        - 用过去时、第三人称
        - 格式：- [角色, 他人 — 简短描述]
        """
        # 构建历史文本用于提取
        history_text = ""
        if history:
            lines = []
            for msg in history[-4:]:
                role = "用户" if msg.get("role") == "user" else char_name
                lines.append(f"{role}：{msg.get('content', '')[:200]}")
            history_text = "\n".join(lines)

        # 提取 prompt
        extract_prompt = (
            f"从以下对话中提取关键事件和关系变化，写入角色 {char_name} 的记忆。\n\n"
            f"对话历史：\n{history_text if history_text else '（无历史）'}\n\n"
            f"当前对话：\n用户：{user_input}\n{char_name}：{ai_response}\n\n"
            f"要求：\n"
            f"- 只记录和 {char_name} 相关的事件和变化\n"
            f"- 格式必须严格按以下格式：\n"
            f"- [{char_name}, 他人 — 简短描述]\n"
            f"  详细描述（一句过去时的话）\n"
            f"- 如果没有重要事件，回复：NO_MEMORY\n"
            f"- 不要添加额外解释\n"
            f"- 重要事件包括：关系变化、重要行为、情感变化、承诺、事件"
        )

        messages = [ChatMessage(role="user", content=extract_prompt)]

        try:
            result = self.provider.chat(messages, temperature=0.3)

            if result.content.strip() == "NO_MEMORY":
                return  # 没有重要事件，不写入

            # 解析结果，写入分支
            memory_block = result.content.strip()
            if memory_block.startswith("-") or memory_block.startswith("-"):
                memory_id = str(uuid.uuid4())[:8]
                self.branch_manager.append_memory(char_name, memory_block, memory_id)

        except Exception as e:
            # 提取失败不影响对话流程
            print(f"记忆提取失败: {e}")

    def confirm(self, item: ExtractedItem, context: SessionContext) -> bool:
        """RoleplayExtractor 不需要 confirm（只生成回复）"""
        return False

    def set_selected_character(self, char_name: str):
        """设置当前选中角色"""
        self.selected_character = char_name
