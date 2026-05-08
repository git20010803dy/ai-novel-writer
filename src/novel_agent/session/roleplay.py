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

        参考：
        - SillyTavern CharMemory：Topic Tag + 叙事性描述
        - Mem0：ADD/UPDATE/DELETE/NONE 操作 + 重要性评分
        - 人类记忆特性：情感标记、遗忘曲线、关联记忆

        流程：
        1. 从用户消息中提取角色相关的关键事件（Mem0 规则：只从用户消息提取）
        2. 对比已有记忆，输出操作：ADD 新事件 / UPDATE 补充已有事件
        3. 标注重要性等级：emotion_high > emotion_medium > emotion_low
        4. 写入分支文件

        Args:
            char_name: 角色名
            session_history: 全部对话历史（即将被清空的）

        Returns:
            "COMPRESSED: N" 表示新增了 N 条记忆
        """
        if not session_history:
            return "NO_MEMORY"

        # 构建对话文本，区分用户消息和角色消息
        history_lines = []
        for msg in session_history:
            role = msg.get("role", "")
            content = msg.get("content", "")
            if role == "user":
                history_lines.append(f"【用户】：{content}")
            else:
                char_name_in_msg = msg.get("char_name", char_name)
                history_lines.append(f"【{char_name_in_msg}】：{content}")

        history_text = "\n".join(history_lines)

        # 已有记忆
        existing_memories = self.branch_manager.get_all_memories(char_name)
        if existing_memories:
            memory_context = f"""===== 已有记忆（对比参考，不要重复）=====
{existing_memories}
===== 已有记忆结束 ====="""
        else:
            memory_context = "（该角色暂无历史记忆）"

        # 角色信息
        cc = self.book.get_character(char_name)
        char_card_context = ""
        if cc:
            char_card_context = f"""===== 角色卡（基本信息，不要重复提取）=====
角色名：{cc.name}
角色设定：{cc.role}。{cc.personality}
说话方式：{cc.speech_style or '无特殊要求'}
===== 角色卡结束 ====="""

        # 压缩提取提示词
        extract_prompt = f"""# 角色记忆压缩任务

## 任务

从对话历史中提取角色 **{char_name}** 的重要事件，与已有记忆对比后，输出需要更新的记忆。

## 核心原则

1. **Mem0 规则：只从用户消息中提取** — 角色说的话是"反应"，用户说的话才是"事件"
2. **重要性评分** — 情感越强烈的事件越重要
3. **去重** — 与已有记忆重复的不重复提取

## 重要性等级

| 等级 | 描述 | 示例 |
|------|------|------|
| emotion_high | 强烈的情感体验，会长期记住 | 告白、离别、冲突、被感动、被刺痛 |
| emotion_medium | 关系变化、重要的承诺或决定 | 答应做某事、关系变亲近、收到礼物 |
| emotion_low | 一般事件，可记可不记 | 日常寒暄、天气讨论 |

---

{char_card_context}

{memory_context}

---

## 对话历史

{history_text}

---

## 输出格式

对每条新记忆，输出：

**[操作类型]** **[重要性等级]**
- [角色, 他人 — 简短描述]
  叙事性描述（过去时、第三人称，已发生的事实）

**[操作类型]** 为以下之一：
- **ADD**：新事件，追加到记忆中
- **UPDATE**：对已有记忆的补充（如角色之前收到礼物，现在送出回礼）
- **NO_CHANGE**：没有新增或更新

**注意**：
- UPDATE 时，在"简短描述"行标注 `[UPDATE: 已有记忆的描述]`
- 如果只是重复已有记忆的内容，输出 NO_CHANGE
- 最多输出 5 条（优先 emotion_high）
- 如果没有值得记住的事件，输出：NO_MEMORY

---

## 示例

### 场景：萨阿黛和明远在白桦林聊天，然后收到他送的礼物

**已有记忆**：
- [萨阿黛, 明远 — 收到雪莲书签]
  明远在雪天校门口递给萨阿黛新诗集的样章。

**对话历史**：
【用户】：明远送给我一个新做的雪莲书签，我很喜欢
【萨阿黛】：是吗？他用什么做的？
【用户】：用晒干的雪莲花茎，他说是从高山采的
【萨阿黛】：这真的很用心，我要回赠他点什么
【用户】：你打算送什么？
【萨阿黛】：我想用花茎做个书签送给他

**输出**：
**[ADD]** **[emotion_medium]**
- [萨阿黛, 明远 — 收到他送的雪莲书签]
  明远用晒干的雪莲花茎制作了书签送给萨阿黛，花是从高山上采的。

**[ADD]** **[emotion_medium]**
- [萨阿黛, 明远 — 决定回赠书签]
  萨阿黛决定用花茎制作书签作为回礼。

---

如果对话中没有值得长期记住的事件，输出：
NO_MEMORY

只输出记忆内容，不要加任何解释。"""

        messages = [ChatMessage(role="user", content=extract_prompt)]

        try:
            result = self.provider.chat(messages, temperature=0.3)
            content = result.content.strip()

            if content == "NO_MEMORY":
                return "NO_MEMORY"

            # 解析输出：提取所有 [操作类型] [重要性等级] 的记忆块
            memory_blocks = self._parse_compression_output(content, char_name)
            if not memory_blocks:
                return "NO_MEMORY"

            # 写入分支文件
            for block in memory_blocks:
                if block.get("action") in ("ADD", "UPDATE"):
                    memory_id = str(uuid.uuid4())[:8]
                    self.branch_manager.append_memory(
                        char_name, block["text"], memory_id, skip_vector=True
                    )

            return f"COMPRESSED: {len(memory_blocks)}"

        except Exception as e:
            print(f"记忆压缩失败: {e}")

        return "NO_MEMORY"

    def _parse_compression_output(
        self, output: str, char_name: str
    ) -> list[dict]:
        """
        解析压缩输出，提取记忆块

        支持的格式：
        **[ADD]** **[emotion_high]**
        - [角色, 他人 — 描述]
          叙事性描述

        **[UPDATE]** **[emotion_medium]**
        - [角色, 他人 — 描述]
          叙事性描述
        """
        import re

        blocks = []
        lines = output.split("\n")
        i = 0
        current_action = None
        current_emotion = None
        current_text = []

        while i < len(lines):
            line = lines[i].strip()

            # 检测操作类型和重要性等级
            # 格式: **[ADD]** **[emotion_high]** 或 **[ADD]****[emotion_high]**
            # 注意：LLM输出用的是方括号 []，如 **[emotion_high]**
            # 正则中：\*匹配字面*，\[匹配字面[，所以\*\*\[ 匹配 **[  
            action_match = re.match(
                r"^\s*\*\*\[(ADD|UPDATE|NO_CHANGE)\]\*\*\s+\*\*\[(emotion_\w+)\]\*\*",
                line,
                re.IGNORECASE,
            )
            if action_match:
                # 保存之前的块
                if current_action and current_text:
                    text = "\n".join(current_text).strip()
                    if text.startswith("-"):
                        blocks.append({
                            "action": current_action,
                            "emotion": current_emotion,
                            "text": text,
                        })
                current_action = action_match.group(1).upper()
                current_emotion = action_match.group(2).lower()
                current_text = []
                i += 1
                continue

            # 检测记忆行
            if line.startswith("- ["):
                current_text.append(line)
                i += 1
                continue

            # 继续当前块
            if current_action and line:
                current_text.append(line)

            i += 1

        # 保存最后一个块
        if current_action and current_text:
            text = "\n".join(current_text).strip()
            if text.startswith("-"):
                blocks.append({
                    "action": current_action,
                    "emotion": current_emotion,
                    "text": text,
                })

        return blocks

    def set_selected_character(self, char_name: str):
        """设置当前选中角色"""
        self.selected_character = char_name

    def confirm(self, item: ExtractedItem, context: SessionContext) -> bool:
        """RoleplayExtractor 不需要 confirm（只生成回复）"""
        return False
