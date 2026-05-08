"""内容提取器 - 可插拔的提取策略"""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Optional
import re

from novel_agent.models.provider import BaseProvider, ChatMessage
from novel_agent.memory.character import CharacterCard
from novel_agent.prompts import PromptManager
from novel_agent.session.models import ExtractedItem, ItemType, ItemAction, ItemStatus, SessionMode
from novel_agent.plot.world import Location, PlotEvent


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

        # Roleplay/Free 模式：直接生成角色扮演回复，不走提取流程
        if context.mode in (SessionMode.ROLEPLAY, SessionMode.FREE):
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
        elif item.type.value in ("world_setting", "location"):
            return self._apply_world_setting(item, context)
        elif item.type.value == "object":
            # object 暂存为 world 的 location
            return self._apply_world_setting(item, context)

        return False

    def _get_system_prompt(self) -> str:
        """获取系统提示"""
        if hasattr(self, 'book') and self.book and self.book.path:
            chars = self.book.list_characters()
            if chars:
                char_infos = []
                for name in chars:
                    cc = self.book.get_character(name)
                    info = f"【{cc.name}】{cc.role}。{cc.personality}"
                    if cc.appearance:
                        info += f"。外貌：{cc.appearance[:80]}"
                    if cc.background:
                        info += f"。背景：{cc.background[:100]}"
                    if cc.speech_style:
                        info += f"。语言风格：{cc.speech_style}"
                    char_infos.append(info)
                return "# 角色设定\n\n" + "\n\n".join(char_infos)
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

对于每个提取的实体，返回：
```
[ITEM]
type: character/event/world_setting
action: create/update
name: 名称
description: 用简洁的自然语言描述这个实体（角色外貌/性格/背景，或事件经过，或地点特点）
reason: 为什么提取这个
[/ITEM]
```

## 规则
- description 用自然语言，不要分字段，写成一整段话即可
- 只提取用户明确提到或强烈暗示的信息
- 角色名优先使用用户提供的
- 如果不确定，宁可忽略也不要编造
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

    def _build_roleplay_prompt(self, user_input: str, context: "SessionContext", session_history: list[dict]) -> str:
        """构建角色扮演提示"""

        # 获取书中已有角色信息
        char_infos = []
        if self.book:
            for name in self.book.list_characters():
                cc = self.book.get_character(name)
                info = f"【{cc.name}】{cc.role}。{cc.personality}"
                if cc.appearance:
                    info += f"。外貌：{cc.appearance[:80]}"
                if cc.background:
                    info += f"。背景：{cc.background[:100]}"
                if cc.speech_style:
                    info += f"。语言风格：{cc.speech_style}"
                char_infos.append(info)

        # 构建对话历史
        history_lines = []
        if session_history:
            for msg in session_history[-6:]:  # 最近6轮
                role = "用户" if msg["role"] == "user" else "助手"
                history_lines.append(f"{role}：{msg['content'][:300]}")

        history_text = "\n".join(history_lines) if history_lines else "（暂无历史）"

        # 判断问题类型，调整回复策略
        q = user_input.strip()
        if any(kw in q for kw in ["什么样子", "外貌", "外观", "长相", "在做", "正在", "场景", "描述"]):
            # 描述性问题 → 输出叙事性描写
            prompt = f"""# 场景描述任务

根据以下角色设定和对话历史，描述当前场景。

## 角色设定
{chr(10).join(char_infos)}

## 对话历史
{history_text}

## 用户要求
"{user_input}"

请用一段生动的叙事性文字描述场景中人物的外貌、动作、神态。只输出描写，不要输出"他说"或"她想"这类叙述者语言。"""
        else:
            # 对话性问题 → 输出角色台词和动作
            prompt = f"""# 角色扮演继续

## 角色设定
{chr(10).join(char_infos)}

## 对话历史
{history_text}

## 用户输入
{user_input}

请根据角色设定和对话历史继续对话。
- 优先输出角色台词，格式如：（动作）"台词"
- 如果用户要求描述场景，也可以用叙事性文字描写人物动作、神态
- 不要输出"他说"、"她想"等叙述者语言
- 严格使用角色的语言风格和行为方式"""

        return prompt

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
                try:
                    item.type = ItemType(type_match.group(1))
                except ValueError:
                    # 忽略未知类型，跳过此项
                    continue

            action_match = re.search(r'action:\s*(\w+)', block)
            if action_match:
                item.action = ItemAction(action_match.group(1))

            name_match = re.search(r'name:\s*(.+)', block)
            if name_match:
                item.name = name_match.group(1).strip()

            # 解析description（自然语言描述，替代原来的data字段）
            desc_match = re.search(r'description:\s*(.+)', block, re.DOTALL)
            if desc_match:
                item.data['description'] = desc_match.group(1).strip()

            # 解析reason
            reason_match = re.search(r'reason:\s*(.+)', block)
            if reason_match:
                item.reason = reason_match.group(1).strip()

            # 判断状态：如果有[待确认]，则标记为待确认
            has_pending = '[待确认' in block
            item.status = ItemStatus.PENDING if has_pending else ItemStatus.CONFIRMED

            items.append(item)

        # 如果没有解析到任何item，尝试从原文简单提取
        if not items:
            items = self._fallback_extract(original_input)

        return items

    def _parse_key_value(self, text: str) -> dict:
        """解析键值对文本 - 支持多行YAML格式"""
        result = {}
        for line in text.split('\n'):
            line = line.strip()
            if not line or line.startswith('#'):
                continue
            if ':' in line:
                key, value = line.split(':', 1)
                key = key.strip()
                value = value.strip()
                if value:
                    result[key] = value
                else:
                    result[key] = ""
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
        """应用角色变更到书中 - 两级提取"""
        if self.book is None:
            return False

        description = item.data.get('description', '')
        if not description:
            return False

        # 第二级提取：从description中用短Context提取字段
        extracted = self._extract_character_fields(item.name, description)
        if not extracted:
            return False

        if item.action == ItemAction.CREATE:
            char = CharacterCard(
                name=item.name,
                role=extracted.get('role', '配角'),
                age=extracted.get('age', '未知'),
                gender=extracted.get('gender', '未知'),
                personality=extracted.get('personality', ''),
                appearance=extracted.get('appearance', ''),
                background=extracted.get('background', ''),
                speech_style=extracted.get('speech_style', ''),
            )
            # 处理无法直接映射的字段：存入 background 附录
            extra_parts = []
            for key in ['habits', 'mannerisms', 'interests', 'vocabulary', 'sentence_patterns']:
                val = extracted.get(key, '')
                if val:
                    extra_parts.append(f"【{key}】{val}")
            if extra_parts:
                existing_bg = char.background or ''
                char.background = existing_bg + ('；' if existing_bg else '') + '；'.join(extra_parts)
            self.book.add_character(char)
            self.book.save()
            return True

        elif item.action == ItemAction.UPDATE:
            char = self.book.get_character(item.name)
            if char:
                # 直接映射的标准字段
                standard_fields = ['role', 'age', 'gender', 'personality', 'appearance',
                                   'background', 'speech_style', 'vocabulary', 'sentence_patterns']
                for key in standard_fields:
                    if key in extracted and hasattr(char, key):
                        current = getattr(char, key)
                        value = extracted[key]
                        if not current or (isinstance(current, str) and len(current) < len(value)):
                            setattr(char, key, value)
                # 无法直接映射的字段：追加到 background（去重）
                extra_parts = []
                for key in ['habits', 'mannerisms', 'interests']:
                    val = extracted.get(key, '')
                    if val:
                        # 同一 key 只取最长值（最丰富的），避免重复
                        tag = f"【{key}】"
                        existing_in_bg = char.background or ''
                        # 查找已存在的同key内容
                        import re
                        existing_vals = re.findall(rf'{re.escape(tag)}(.*?)(?=；【|\Z)', existing_in_bg, re.DOTALL)
                        if existing_vals:
                            # key已存在，只在新值更长时更新
                            longest = max(existing_vals, key=len)
                            if len(val) > len(longest):
                                # 替换旧的
                                old_entry = tag + longest
                                new_entry = tag + val
                                char.background = existing_in_bg.replace(old_entry, new_entry, 1)
                        else:
                            # key不存在，直接追加
                            extra_parts.append(f"【{key}】{val}")
                if extra_parts:
                    current_bg = char.background or ''
                    char.background = current_bg + ('；' if current_bg else '') + '；'.join(extra_parts)
                self.book.save()
                return True

        return False

    def _extract_character_fields(self, name: str, description: str) -> dict:
        """从角色描述中提取标准字段（第二级提取，Context短，格式约束稳定）"""
        prompt = f"""从以下角色描述中提取信息，输出标准JSON格式：

角色名：{name}
描述：{description}

输出格式（只返回一个JSON对象，不要其他内容）：
{{
  "role": "主角/配角/反派/路人（如描述中明确指出，否则写\"配角\"）",
  "age": "年龄，如未提及写\"未知\"",
  "gender": "性别，如未提及写\"未知\"",
  "personality": "性格特点，一句话概括",
  "appearance": "外貌特征，简洁描述（不要重复性格）",
  "background": "背景故事，简洁描述",
  "habits": "行为习惯，如\"习惯将纸张倾斜三十度写字\"（行为而非心理）",
  "mannerisms": "行为特点/小动作，如\"无意识绕辫梢\"\"敲手指\"（具体动作描写）",
  "speech_style": "语言风格，如\"说话带草原口音\"\"常用倒装句\"",
  "interests": "兴趣爱好，如\"喜爱《窄门》""喜欢收集树叶\""
}}

如果描述中未提及某项，写空字符串。不要编造信息。"""

        try:
            response = self.provider.chat(
                [ChatMessage(role="user", content=prompt)],
                temperature=0.3,
                max_tokens=800,
            )
            import json
            # 提取JSON
            content = response.content.strip()
            # 尝试从```中提取
            import re
            json_match = re.search(r'\{.*\}', content, re.DOTALL)
            if json_match:
                return json.loads(json_match.group(0))
            return {}
        except Exception:
            return {}

    def _apply_event(self, item: "ExtractedItem", context: "SessionContext") -> bool:
        """应用事件到书中"""
        if self.book is None:
            return False
        # 确保 world 已初始化
        if self.book.world is None:
            self.book.init_world()

        description = item.data.get('description', '')
        if not description:
            return False

        # 第二级提取：从description中提取事件字段
        extracted = self._extract_event_fields(item.name, description)
        if not extracted:
            return False

        event = PlotEvent(
            id=f"event_{item.name[:20]}",
            timestamp=extracted.get('timestamp', '未知时间'),
            description=extracted.get('description', description),
            participants=extracted.get('participants', []),
            outcome=extracted.get('outcome', ''),
        )
        self.book.world.add_event(event)
        self.book.save()
        return True

    def _apply_world_setting(self, item: "ExtractedItem", context: "SessionContext") -> bool:
        """应用世界设定（地点）到书中"""
        if self.book is None:
            return False
        # 确保 world 已初始化
        if self.book.world is None:
            self.book.init_world()

        description = item.data.get('description', '')
        if not description:
            return False

        # 第二级提取：从description中提取地点字段
        extracted = self._extract_location_fields(item.name, description)
        if not extracted:
            return False

        location = Location(
            id=f"loc_{item.name[:20]}",
            name=item.name,
            description=extracted.get('description', description),
            characters_present=extracted.get('characters_present', []),
        )
        self.book.world.add_location(location)
        self.book.save()
        return True

    def _extract_event_fields(self, name: str, description: str) -> dict:
        """从事件描述中提取标准字段（第二级提取）"""
        prompt = f"""从以下事件描述中提取信息，输出标准JSON格式：

事件名：{name}
描述：{description}

输出格式（只返回一个JSON对象，不要其他内容）：
{{
  "timestamp": "故事内时间，如\"1992年9月\"或\"第3天\"",
  "description": "事件的主要内容，一句话概括",
  "participants": ["参与者1", "参与者2"],
  "outcome": "事件结果或影响"
}}

如果描述中未提及某项，写空字符串。不要编造信息。"""

        try:
            response = self.provider.chat(
                [ChatMessage(role="user", content=prompt)],
                temperature=0.3,
                max_tokens=500,
            )
            import json
            content = response.content.strip()
            json_match = re.search(r'\{.*\}', content, re.DOTALL)
            if json_match:
                result = json.loads(json_match.group(0))
                # participants可能是字符串，尝试解析
                if isinstance(result.get('participants'), str):
                    import ast
                    try:
                        result['participants'] = ast.literal_eval(result['participants'])
                    except Exception:
                        result['participants'] = []
                return result
            return {}
        except Exception:
            return {}

    def _extract_location_fields(self, name: str, description: str) -> dict:
        """从地点描述中提取标准字段（第二级提取）"""
        prompt = f"""从以下地点描述中提取信息，输出标准JSON格式：

地点名：{name}
描述：{description}

输出格式（只返回一个JSON对象，不要其他内容）：
{{
  "description": "地点的主要特征，一句话概括",
  "characters_present": ["出现在这里的角色1", "角色2"]
}}

如果描述中未提及某项，写空字符串。不要编造信息。"""

        try:
            response = self.provider.chat(
                [ChatMessage(role="user", content=prompt)],
                temperature=0.3,
                max_tokens=500,
            )
            import json
            content = response.content.strip()
            json_match = re.search(r'\{.*\}', content, re.DOTALL)
            if json_match:
                result = json.loads(json_match.group(0))
                if isinstance(result.get('characters_present'), str):
                    import ast
                    try:
                        result['characters_present'] = ast.literal_eval(result['characters_present'])
                    except Exception:
                        result['characters_present'] = []
                return result
            return {}
        except Exception:
            return {}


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
