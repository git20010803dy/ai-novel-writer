"""角色对话提取器 - 参考 SillyTavern CharMemory

特点：
- 只传选中角色的信息给 LLM
- 对话时注入全量分支记忆（LLM 自己判断相关）
- 满 N 轮对话时触发压缩：提取关键事件写入分支 md（不更新角色卡）
- 不做向量检索，依赖 LLM 语义判断

对话流程（参考 SillyTavern CharMemory）：
- 0 ~ max_history 轮：纯上下文，1 次 LLM 调用
- 满 max_history 轮时：compress_and_save() → 压缩历史 → 写入分支 → 清空，保留最近 keep_recent 条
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
    角色对话提取器（参考 SillyTavern CharMemory）

    与 EnrichmentExtractor 的区别：
    - 只传选中角色的信息（不是所有角色）
    - 对话时注入全量分支记忆（LLM 自己判断相关）
    - 满 N 轮触发压缩，不每轮提取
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
        2. 构建角色信息（只选中角色 + 全量分支记忆）
        3. 构建对话历史（只含最近 N 条）
        4. 构建 prompt 并调用 LLM
        """
        # 获取选中角色
        selected = context.selected_character or self.selected_character
        if not selected:
            return ExtractionResult(
                items=[],
                response="请先选择一个角色进行对话",
                needs_confirm=False,
                context_update={},
            )

        # 1. 构建角色信息（只选中角色）
        char_info = self._build_char_info(selected)

        # 2. 构建对话历史（只含最近 N 条）
        history_text = self._build_history_text(session_history, selected)

        # 3. 构建 prompt
        prompt = self._build_prompt(user_input, char_info, history_text)

        # 4. 调用 LLM
        messages = [
            ChatMessage(role="system", content=self._get_system_prompt()),
            ChatMessage(role="user", content=prompt),
        ]
        response = self.provider.chat(messages, temperature=0.8)

        return ExtractionResult(
            items=[],
            response=response.content,
            needs_confirm=False,
            context_update={},
        )

    def _build_char_info(self, char_name: str) -> str:
        """构建选中角色的信息（只选中的角色 + 全量分支记忆）"""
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

        # 注入全量分支记忆（LLM 自己判断哪些相关，不做向量检索）
        memories = self.branch_manager.get_all_memories(char_name)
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

    def compress_and_save(
        self,
        char_name: str,
        session_history: list[dict],
    ) -> str:
        """
        压缩历史对话，提取关键事件写入分支 md

        参考 SillyTavern CharMemory 压缩提示词：
        - 从全部 session_history 中提取关键事件
        - 格式：[角色, 他人 — 简短描述] + 详细描述（过去时、第三人称）
        - 只提取"角色会在几周后主动提起"的事件
        - 最多生成5条

        Args:
            char_name: 角色名
            session_history: 全部对话历史（即将被清空的）

        Returns:
            "COMPRESSED: N" 表示写入了 N 条记忆，"NO_MEMORY" 表示无重要事件
        """
        if not session_history:
            return "NO_MEMORY"

        # 构建历史文本
        history_lines = []
        for msg in session_history:
            role = msg.get("role", "")
            content = msg.get("content", "")
            if role == "user":
                history_lines.append(f"用户：{content}")
            else:
                char_name_in_msg = msg.get("char_name", char_name)
                history_lines.append(f"{char_name_in_msg}：{content}")

        history_text = "\n".join(history_lines)

        # 已有记忆（用于避免重复提取）
        existing_memories = self.branch_manager.get_all_memories(char_name)
        if existing_memories:
            memory_context = f"""===== START EXTRACTED MEMORIES =====
{existing_memories}
===== END EXTRACTED MEMORIES ====="""
        else:
            memory_context = "（该角色暂无历史记忆）"

        # 角色信息（边界约束，防止重复提取角色特征）
        cc = self.book.get_character(char_name)
        char_card_context = ""
        if cc:
            char_card_context = f"""===== CHARACTER CARD BOUNDARY =====
角色名：{cc.name}
角色设定：{cc.role}。{cc.personality}
说话方式：{cc.speech_style or '无特殊要求'}
===== END CHARACTER CARD BOUNDARY ====="""

        # 压缩提取提示词（参考 CharMemory 5部分结构）
        extract_prompt = f"""# 记忆提取任务

{char_card_context}

{memory_context}

## 对话历史（待提取）
{history_text}

---

## 提取要求

请从对话历史中提取角色 **{char_name}** 相关的关键事件，写入角色记忆。

### Topic Tag 格式（必须，第一行）
```
- [角色名, 他人 — 简短具体描述]
  详细描述（一句话，过去时，第三人称）
```

### 重要规则
1. **Topic Tag 必须放第一行** — 描述要具体（"第一次见面" 而非 "重要事件"）
2. **只提取结果，不提取过程** — 避免逐句描写
3. **过去时、第三人称** — "萨阿黛送给了明远一个书签" 而非 "萨阿黛正在做书签"
4. **只提取"角色会在几周后主动提起"的事件**
5. **最多生成5条记忆**（如果对话中事件不足3条，只生成实际有的）
6. **不要重复已有记忆中的事件**

### 不要提取
- 角色的基本性格特征（已在角色卡中）
- 临时状态（"今天心情不错"）
- 纯对话内容（除非有重要事件发生）
- 元叙事（"角色扮演开始了"）

### 如果没有重要事件
回复：NO_MEMORY

### 输出格式
只输出记忆内容，不要添加额外解释。"""

        messages = [ChatMessage(role="user", content=extract_prompt)]

        try:
            result = self.provider.chat(messages, temperature=0.3)

            if result.content.strip() == "NO_MEMORY":
                return "NO_MEMORY"

            memory_block = result.content.strip()
            if memory_block.startswith("-"):
                # 追加写入分支文件
                memory_id = str(uuid.uuid4())[:8]
                self.branch_manager.append_memory(
                    char_name, memory_block, memory_id, skip_vector=True
                )

                # 统计写入了多少条（以 - 开头的行为计数）
                count = len([l for l in memory_block.split("\n") if l.strip().startswith("-")])
                return f"COMPRESSED: {count}"

        except Exception as e:
            print(f"记忆压缩失败: {e}")

        return "NO_MEMORY"

    def set_selected_character(self, char_name: str):
        """设置当前选中角色"""
        self.selected_character = char_name

    def confirm(self, item: ExtractedItem, context: SessionContext) -> bool:
        """RoleplayExtractor 不需要 confirm（只生成回复）"""
        return False
