"""内容提取器 - 可插拔的提取策略"""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Optional
import re

from novel_agent.models.provider import BaseProvider, ChatMessage
from novel_agent.memory.character import CharacterCard
from novel_agent.prompts import PromptManager
from novel_agent.session.models import ExtractedItem, ItemType, ItemAction, ItemStatus


@dataclass
class ExtractionResult:
    """提取结果"""
    items: list  # ExtractedItem列表
    response: str  # 给用户的回复文本
    needs_confirm: bool  # 是否有待确认项
    context_update: dict  # 需要更新的上下文


class ContentExtractor(ABC):
    """内容提取器协议"""

    @abstractmethod
    def extract(self, user_input: str, context: "SessionContext", session_history: list[dict]) -> ExtractionResult:
        """从用户输入中提取信息"""
        pass

    @abstractmethod
    def confirm(self, item: "ExtractedItem", context: "SessionContext") -> bool:
        """确认某项并应用到目标"""
        pass


class EnrichmentExtractor(ContentExtractor):
    """
    丰富设定提取器
    - 从用户输入中识别并提取：角色信息、事件、世界设定
    - 对模糊信息标注待确认
    - 支持创建和更新操作
    """

    def __init__(self, provider: BaseProvider, book: "Book" = None):
        self.provider = provider
        self.book = book
        self.prompt_manager = PromptManager.get_instance()

    def extract(self, user_input: str, context: "SessionContext", session_history: list[dict]) -> ExtractionResult:
        """从用户输入中提取设定信息"""

        # 构建提示
        prompt = self._build_extraction_prompt(user_input, context, session_history)

        messages = [
            ChatMessage(role="system", content=self._get_system_prompt()),
            ChatMessage(role="user", content=prompt),
        ]

        response = self.provider.chat(messages, temperature=0.3, max_tokens=4000)

        # 解析响应
        items = self._parse_extraction_response(response.content, user_input)

        # 生成用户回复
        response_text = self._generate_response(items, context)

        return ExtractionResult(
            items=items,
            response=response_text,
            needs_confirm=any(i.status.value == "pending" for i in items),
            context_update={"referenced_names": self._extract_names(user_input)},
        )

    def confirm(self, item: "ExtractedItem", context: "SessionContext") -> bool:
        """确认某项并应用到书中"""
        if self.book is None:
            return False

        if item.type.value == "character":
            return self._apply_character(item, context)
        elif item.type.value == "event":
            return self._apply_event(item, context)
        elif item.type.value == "world_setting":
            return self._apply_world_setting(item, context)

        return False

    def _get_system_prompt(self) -> str:
        """获取系统提示"""
        return """# 小说设定提取器

你是小说创作的助手，负责从用户的输入中提取和丰富小说设定信息。

## 你的任务

1. **识别命名实体**：从用户输入中识别角色、地点、事件等
2. **判断操作类型**：
   - CREATE：新建一个角色/地点/事件
   - UPDATE：更新已有角色/地点/事件的属性
3. **处理模糊信息**：
   - 如果某个属性不明确，标注"待确认"
   - 在回复中给出建议值
4. **关系识别**：识别角色之间的关系

## 输出格式

对于每个提取的项目，返回：
```
[ITEM]
type: character/event/world_setting
action: create/update
name: 名称
data:
  属性1: 值1
  属性2: [值2]  # 带[]表示需要确认
changes:  # 仅update
  属性: 新值
reason: 为什么建议这个操作
[/ITEM]
```

## 规则

- 只提取用户明确提到或强烈暗示的信息
- 对于模糊信息用[待确认]标注
- 不要编造信息
- 角色名优先使用用户提供的
- 如果信息完整且明确，标注为confirmed
"""

    def _build_extraction_prompt(self, user_input: str, context: "SessionContext", session_history: list[dict]) -> str:
        """构建提取提示"""

        # 获取书中已有的角色列表
        existing_chars = []
        if self.book:
            for name, char in self.book.characters.items():
                existing_chars.append(f"- {name}: {char.role}")

        prompt_parts = [f"# 用户输入\n{user_input}"]

        # 添加上下文信息
        if context.target_type:
            prompt_parts.append(f"\n# 当前目标\n正在操作: {context.target_type} (ID: {context.target_id})")

        if existing_chars:
            prompt_parts.append(f"\n# 已有角色\n" + "\n".join(existing_chars))

        if context.recent_characters:
            names = [c["name"] for c in context.recent_characters[-3:]]
            prompt_parts.append(f"\n# 最近提及的角色\n{', '.join(names)}")

        # 添加会话历史（最近3轮）
        if session_history:
            prompt_parts.append("\n# 最近对话")
            for msg in session_history[-3:]:
                role = "用户" if msg["role"] == "user" else "助手"
                prompt_parts.append(f"- {role}: {msg['content'][:200]}")

        return "\n".join(prompt_parts)

    def _parse_extraction_response(self, response: str, original_input: str) -> list:
        """解析LLM响应"""
        items = []

        # 简单的正则解析 [ITEM]...[/ITEM] 块
        item_pattern = re.compile(r'\[ITEM\](.*?)\[/ITEM\]', re.DOTALL)
        for match in item_pattern.finditer(response):
            block = match.group(1)

            item = ExtractedItem()

            # 解析字段
            type_match = re.search(r'type:\s*(\w+)', block)
            if type_match:
                item.type = ItemType(type_match.group(1))

            action_match = re.search(r'action:\s*(\w+)', block)
            if action_match:
                item.action = ItemAction(action_match.group(1))

            name_match = re.search(r'name:\s*(.+)', block)
            if name_match:
                item.name = name_match.group(1).strip()

            # 解析data部分
            data_section = re.search(r'data:(.*?)(changes:|reason:|$)', block, re.DOTALL)
            if data_section:
                data_text = data_section.group(1).strip()
                item.data = self._parse_key_value(data_text)

            # 解析changes
            changes_section = re.search(r'changes:(.*?)(reason:|$)', block, re.DOTALL)
            if changes_section:
                changes_text = changes_section.group(1).strip()
                item.changes = self._parse_key_value(changes_text)

            # 解析reason
            reason_match = re.search(r'reason:\s*(.+)', block)
            if reason_match:
                item.reason = reason_match.group(1).strip()

            # 判断状态：如果有[待确认]，则标记
            has_pending = '[待确认]' in block or '[' in str(item.data) or '[' in str(item.changes)
            item.status = ItemStatus.PENDING if has_pending else ItemStatus.CONFIRMED

            items.append(item)

        # 如果没有解析到任何item，尝试从原文简单提取
        if not items:
            items = self._fallback_extract(original_input)

        return items

    def _parse_key_value(self, text: str) -> dict:
        """解析键值对文本"""
        result = {}
        for line in text.split('\n'):
            line = line.strip()
            if not line or line.startswith('#'):
                continue
            if ':' in line:
                key, value = line.split(':', 1)
                result[key.strip()] = value.strip()
        return result

    def _fallback_extract(self, user_input: str) -> list:
        """兜底提取：简单的关键词匹配"""
        items = []

        # 简单的角色名提取（以"叫/名为/是"等关键词）
        char_pattern = re.compile(r'(?:创建|添加|新建|角色)[:：]?\s*([^\s，,，]+', re.IGNORECASE)
        for match in char_pattern.finditer(user_input):
            items.append(ExtractedItem(
                type=ItemType.CHARACTER,
                action=ItemAction.CREATE,
                name=match.group(1),
                summary=f"从输入中识别到角色名：{match.group(1)}",
                reason="用户提到创建角色",
            ))

        return items

    def _extract_names(self, text: str) -> list:
        """提取文本中提到的名字"""
        # 简单实现：提取引号内、冒号后的内容
        names = []

        # 提取"XXX说"、"XXX道"等对话格式中的名字
        speaker_pattern = re.compile(r'["""]([^"""]+)["""]\s*[说问道叫喊]|([^\s，,。！]+)\s*[说问道叫喊]')
        for match in speaker_pattern.finditer(text):
            name = match.group(1) or match.group(2)
            if name and len(name) <= 4:
                names.append(name)

        return list(set(names))

    def _generate_response(self, items: list, context: "SessionContext") -> str:
        """生成给用户的回复"""
        if not items:
            return "我没有提取到明确的设定信息。请提供更多细节，比如角色的名称、性格或背景。"

        lines = ["我提取到以下信息：\n"]

        for i, item in enumerate(items, 1):
            status_mark = "⚠️ 待确认" if item.status == ItemStatus.PENDING else "✅"
            lines.append(f"{i}. {item.type.value} {status_mark}")
            lines.append(f"   名称: {item.name}")

            if item.type == ItemType.CHARACTER:
                if item.data:
                    lines.append(f"   信息: {self._format_dict(item.data)}")
                if item.changes:
                    lines.append(f"   变更: {self._format_dict(item.changes)}")

            if item.reason:
                lines.append(f"   原因: {item.reason}")

            lines.append("")

        pending = [i for i in items if i.status == ItemStatus.PENDING]
        if pending:
            lines.append(f"请确认以上信息（共{len(pending)}项待确认）。输入'确认'接受，或指出需要修改的部分。")

        return "\n".join(lines)

    def _format_dict(self, d: dict) -> str:
        """格式化字典为可读字符串"""
        parts = []
        for k, v in d.items():
            if isinstance(v, str) and v.startswith("[") and v.endswith("]"):
                parts.append(f"{k}={v}")
            else:
                parts.append(f"{k}={v}")
        return ", ".join(parts) if parts else ""

    def _apply_character(self, item: "ExtractedItem", context: "SessionContext") -> bool:
        """应用角色变更到书中"""
        if self.book is None:
            return False

        if item.action == ItemAction.CREATE:
            # 创建新角色
            char = CharacterCard(
                name=item.name,
                role=item.data.get("role", "未知"),
                personality=item.data.get("personality", ""),
                appearance=item.data.get("appearance", ""),
                background=item.data.get("background", ""),
            )
            self.book.add_character(char)
            self.book.save()
            return True

        elif item.action == ItemAction.UPDATE:
            # 更新已有角色
            char = self.book.get_character(item.name)
            if char:
                for key, value in item.changes.items():
                    if hasattr(char, key):
                        setattr(char, key, value)
                self.book.save()
                return True

        return False

    def _apply_event(self, item: "ExtractedItem", context: "SessionContext") -> bool:
        """应用事件到书中"""
        # TODO: 实现事件添加
        return False

    def _apply_world_setting(self, item: "ExtractedItem", context: "SessionContext") -> bool:
        """应用世界设定到书中"""
        # TODO: 实现世界设定添加
        return False


class RoleplayExtractor(ContentExtractor):
    """
    角色扮演提取器（未来扩展）
    - 管理多角色对话上下文
    - 提取角色行动和对话
    - 更新角色状态
    """

    def __init__(self, provider: BaseProvider, book: "Book" = None):
        self.provider = provider
        self.book = book

    def extract(self, user_input: str, context: "SessionContext", session_history: list[dict]) -> ExtractionResult:
        """从对话中提取角色扮演内容"""

        # 构建角色扮演提示
        prompt = self._build_roleplay_prompt(user_input, context, session_history)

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

    def confirm(self, item: "ExtractedItem", context: "SessionContext") -> bool:
        """角色扮演不需要确认"""
        return False

    def _get_system_prompt(self) -> str:
        return """你是一个角色扮演助手。"""

    def _build_roleplay_prompt(self, user_input: str, context: "SessionContext", session_history: list[dict]) -> str:
        return user_input
