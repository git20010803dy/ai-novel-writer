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
        2. 按需检索相关记忆（关键词匹配，不是全量）
        3. 构建角色信息（只传角色名 + 说话方式 + 相关记忆，不传完整角色卡）
        4. 构建对话历史
        5. 调用 LLM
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

        # 1. 按需检索相关记忆（关键词匹配）
        retrieved_memories = self._retrieve_relevant_memories(
            user_input, session_history, selected
        )

        # 2. 构建角色信息（不传完整角色卡）
        char_info = self._build_char_info(selected, retrieved_memories)

        # 3. 构建对话历史（只含最近 N 条）
        history_text = self._build_history_text(session_history, selected)

        # 4. 构建 prompt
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

    def _retrieve_relevant_memories(
        self, user_input: str, session_history: list[dict], char_name: str
    ) -> str:
        """
        用关键词匹配从分支记忆文件中检索相关记忆

        参考 SillyTavern Vector Storage 的按需检索理念，
        用简单的关键词匹配替代 embedding 语义搜索。

        流程：
        1. 从用户输入 + 最近对话中提取关键词（中文2-4字词 + 英文单词）
        2. 读取分支记忆文件
        3. 用关键词匹配，返回相关记忆块
        """
        import re

        # 1. 提取关键词
        # 合并用户输入和最近对话
        recent_texts = [user_input]
        for msg in session_history[-6:]:
            recent_texts.append(msg.get("content", ""))

        combined_text = " ".join(recent_texts)

        # 提取中文关键词：2-4字词（通过滑动窗口）
        # 停用词
        stop_words = {
            "的", "了", "是", "在", "我", "你", "他", "她", "它", "们",
            "和", "与", "或", "这", "那", "个", "一", "有", "没有",
            "什么", "怎么", "如何", "为什么", "吗", "呢", "吧", "啊",
            "哦", "嗯", "好", "对", "来", "去", "做", "给", "带",
            "愿意", "喜欢", "可以", "会", "能", "想", "要", "说",
            "看", "走", "到", "过", "把", "被", "从", "向", "对",
            "跟", "为", "但", "却", "而", "且", "或者", "还是",
            "真的", "真的", "不是", "就是", "还是", "已经",
        }
        
        keywords = set()
        
        # 中文：滑动窗口提取2-4字词
        chinese_text = re.sub(r'[a-zA-Z0-9\s]', '', combined_text)
        for length in [2, 3, 4]:
            for i in range(len(chinese_text) - length + 1):
                word = chinese_text[i:i+length]
                if word not in stop_words:
                    keywords.add(word)
        
        # 英文单词
        english_words = re.findall(r'[a-zA-Z]{3,}', combined_text)
        keywords.update(w.lower() for w in english_words)
        
        # 过滤太短的关键词
        keywords = [k for k in keywords if len(k) >= 2]
        
        if not keywords:
            return ""

        # 2. 读取分支记忆文件
        branch_file = Path(self.book.path) / "dialogue_branches" / f"{char_name}_branch.md"
        if not branch_file.exists():
            return ""

        with open(branch_file, "r", encoding="utf-8") as f:
            content = f.read()

        if not content.strip():
            return ""

        # 3. 解析记忆块
        memory_blocks = []
        current_block = []
        in_memory = False

        for line in content.split("\n"):
            if "<memory>" in line:
                in_memory = True
                current_block = []
            elif "</memory>" in line and in_memory:
                in_memory = False
                if current_block:
                    memory_blocks.append("\n".join(current_block))
            elif in_memory:
                current_block.append(line)

        if not memory_blocks:
            return ""

        # 4. 关键词匹配
        scored_blocks = []
        for block in memory_blocks:
            match_count = 0
            block_lower = block.lower()
            
            for kw in keywords:
                if kw.lower() in block_lower:
                    match_count += 1

            if match_count > 0:
                topic_match = re.search(r"- \[([^\]]+)\]", block)
                topic = topic_match.group(1) if topic_match else block[:50]
                scored_blocks.append({
                    "block": block,
                    "match_count": match_count,
                    "topic": topic,
                })

        if not scored_blocks:
            return ""

        # 按匹配数排序，取前 3 个
        scored_blocks.sort(key=lambda x: x["match_count"], reverse=True)
        top_blocks = scored_blocks[:3]

        # 构建检索结果
        result_lines = ["## 相关记忆"]
        for sb in top_blocks:
            result_lines.append(f"\n{sb['block']}")

        return "\n".join(result_lines)

    def _build_char_info(self, char_name: str, retrieved_memories: str = "") -> str:
        """
        构建角色信息

        注意：对话时不传完整角色卡！
        只在压缩/提取时传角色卡作为边界。
        对话时只传相关记忆 + 角色名称。
        """
        cc = self.book.get_character(char_name)
        if not cc:
            return f"【{char_name}】角色信息未找到"

        info_parts = []

        # 对话时只传角色名，完整角色卡在压缩时传
        info_parts.append(f"【角色名】：{cc.name}")

        # 说话方式（必要的语言特征）
        if cc.speech_style:
            info_parts.append(f"【说话方式】：{cc.speech_style}")

        # 注入检索到的相关记忆（不是全量）
        if retrieved_memories:
            info_parts.append(f"\n{retrieved_memories}")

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

        # 压缩提取提示词（参考 SillyTavern CharMemory 5 部分结构）
        extract_prompt = f"""# 角色记忆提取任务

## 任务

从对话历史中提取角色 **{char_name}** 的重要事件，与已有记忆对比后，输出需要更新的记忆。

---

## 1. 边界上下文

{char_card_context}

---

## 2. 已有记忆（对比参考，不要重复）

{memory_context}

---

## 3. 提取规则

1. **Topic Tag** 作为第一行：`[角色名, 他人 — 简短描述]`
2. 每块最多 **5 条 bullet**（不含 topic tag）
3. 第三人称、过去时、角色的视角
4. 只提取"发生了什么"，不提取"讨论了什么"
5. 情感越强烈的事件越重要（emotion_high > emotion_medium > emotion_low）
6. 只从**用户消息**中提取事件（角色说的是"反应"，用户说的才是"事件"）

---

## 4. WHAT TO EXTRACT（提取什么）

- 关系变化（新的连接、疏远、冲突）
- 重要事件及结果
- 情感转折点
- 角色做出的承诺或决定
- 具体的物品赠送或接收
- 角色主动提起的过往

**检验标准**：这个角色会在数周或数月后主动提起这件事吗？

---

## 5. DO NOT EXTRACT（不要提取）

- 角色卡已有的特征（card-trait leakage）
- 元叙述（"她告诉他关于 X"——应该直接写 X 的事实）
- 按部就班的场景描述（房间、天气、穿着）
- 临时身体状态
- 对话语录（应该提炼成事实，而不是抄录）
- 日常寒暄、可有可无的闲聊

---

## 对话历史

{history_text}

---

## 输出格式

对每条新记忆或更新，输出：

**[操作类型]** **[重要性等级]**
- [角色, 他人 — 简短描述]
  叙事性描述（过去时、第三人称）

**操作类型**：
- **ADD**：新事件，追加到记忆中
- **UPDATE**：对已有记忆的补充
- **NO_CHANGE**：没有变化

**重要性等级**：
- **emotion_high**：强烈情感体验，会长期记住（告白、离别、冲突、被感动）
- **emotion_medium**：关系变化、重要承诺或决定
- **emotion_low**：一般事件

**注意**：
- UPDATE 时，在 topic tag 标注 `[UPDATE: 原记忆描述]`
- 最多输出 5 条（优先 emotion_high）
- 没有值得记住的事件，输出：NO_MEMORY

---

## 示例

**已有记忆**：
<memory>
- [萨阿黛, 明远 — 收到雪莲书签]
  明远在雪天校门口递给萨阿黛新诗集的样章。
</memory>

**对话历史**：
【用户】：明远送给我一个新做的雪莲书签，我很喜欢
【萨阿黛】：是吗？他用什么做的？
【用户】：用晒干的花茎，他说是从高山采的
【萨阿黛】：这真的很用心，我要回赠他点什么

**输出**：
**[ADD]** **[emotion_medium]**
- [萨阿黛, 明远 — 收到雪莲书签]
  明远用晒干的花茎制作了书签送给萨阿黛，花是从高山上采的。

**[ADD]** **[emotion_medium]**
- [萨阿黛, 明远 — 决定回赠]
  萨阿黛决定用花茎制作书签作为回礼。

---

如果没有值得长期记住的事件，输出：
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
