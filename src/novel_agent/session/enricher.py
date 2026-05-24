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

# 可选导入 BranchManager，避免循环依赖
try:
    from novel_agent.session.branch_manager import BranchManager
except ImportError:
    BranchManager = None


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

    def __init__(
        self,
        provider: BaseProvider,
        book: "Book" = None,
        branch_manager = None,
        config: dict = None,
    ):
        self.provider = provider
        self.book = book
        self.prompt_manager = PromptManager.get_instance()
        self.branch_manager = branch_manager  # 分支管理器（可选）

        # 可配置参数（从外部传入，避免写死）
        cfg = config or {}
        # 提取相关
        self.extract_temperature = cfg.get("extract_temperature", 0.3)
        self.extract_max_tokens = cfg.get("extract_max_tokens", 4000)
        self.history_lines = cfg.get("history_lines", 3)  # 构建提示词时用最近几轮
        # 角色扮演相关
        self.roleplay_temperature = cfg.get("roleplay_temperature", 0.8)
        # 第二轮提取相关
        self.refine_temperature = cfg.get("refine_temperature", 0.3)
        self.refine_max_tokens = cfg.get("refine_max_tokens", 600)
        # 事件/地点提取相关
        self.event_temperature = cfg.get("event_temperature", 0.3)
        self.event_max_tokens = cfg.get("event_max_tokens", 500)
        self.location_max_tokens = cfg.get("location_max_tokens", 500)
        # 新角色卡格式：legacy(单yaml) / new(三文件soul+memory+relationships)
        self.character_card_format = cfg.get("character_card_format", "new")

    def extract(self, user_input: str, context: "SessionContext", session_history: list[dict]) -> ExtractionResult:
        """从用户输入中提取设定信息"""

        # Roleplay/Free 模式：直接生成角色扮演回复，不走提取流程
        if context.mode in (SessionMode.ROLEPLAY, SessionMode.FREE):
            prompt = self._build_roleplay_prompt(user_input, context, session_history)
            messages = [
                ChatMessage(role="system", content=self._get_system_prompt()),
                ChatMessage(role="user", content=prompt),
            ]
            response = self.provider.chat(messages, temperature=self.roleplay_temperature)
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

        response = self.provider.chat(
            messages,
            temperature=self.extract_temperature,
            max_tokens=self.extract_max_tokens,
        )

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
        """获取系统提示（新三要素结构：soul/memory/relationships）"""
        return """你是文本解析器。从用户输入提取角色与世界信息，只输出JSON，不解释。

角色信息按以下三要素结构输出：
- soul（人格核心）：personality、speech_style、core_traits、appearance、habits、mannerisms、interests
- memory（动态记忆）：background、state（location/mood/goal/recent_events）、age、gender
- relationships（关系）：relationships 数组

格式：
{
  "characters": [{
    "name": null,
    "role": null,
    "soul": {
      "personality": null,
      "speech_style": {"accent": null, "overall_style": null, "tone": null},
      "core_traits": [{"trait": null, "example": null}],
      "appearance": null,
      "habits": null,
      "mannerisms": null,
      "interests": null
    },
    "memory": {
      "background": null,
      "age": null,
      "gender": null,
      "state": {"location": null, "mood": null, "goal": null, "recent_events": []}
    },
    "relationships": [{"target": null, "type": null, "status": null, "history": null}]
  }],
  "world": {
    "locations": [{"id": null, "name": null, "description": {"environment": null, "atmosphere": null, "features": null}, "characters_present": []}],
    "events": [{"id": null, "timestamp": null, "description": null, "participants": [], "outcome": null}]
  }
}

规则：
- 只填文本中已有的信息，未提及的保留null或[]。
- role可选：主角/配角/反派/路人；gender可选：男/女/非二元/未知。
- 多个对象就增加数组元素。
- 仅输出```json代码块，无其他文字。"""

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
            names = [c["name"] for c in context.recent_characters[-self.history_lines:]]
            prompt_parts.append(f"\n# 最近提及的角色\n{', '.join(names)}")

        # 添加会话历史（最近N轮）
        if session_history:
            prompt_parts.append("\n# 最近对话")
            for msg in session_history[-self.history_lines:]:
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
            for msg in session_history[-self.history_lines:]:  # 最近N轮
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
        """解析LLM响应的JSON格式输出"""
        items = []

        import json, re

        # 提取 ```json ... ``` 块
        json_match = re.search(r'```json\s*([\s\S]*?)\s*```', response)
        if not json_match:
            # 尝试直接找 { ... }
            json_match = re.search(r'\{[\s\S]*\}', response)

        if not json_match:
            return []

        try:
            json_str = json_match.group(1).strip() if json_match.lastindex else json_match.group(0).strip()
            data = json.loads(json_str)
        except json.JSONDecodeError:
            return []

        # 解析角色
        for char_data in data.get("characters", []):
            if not char_data.get("name"):
                continue

            item = ExtractedItem()
            item.type = ItemType.CHARACTER
            item.action = ItemAction.CREATE
            item.name = char_data["name"]
            item.status = ItemStatus.CONFIRMED

            # 适配新三要素结构：soul/memory/relationships
            soul = char_data.get("soul", {}) or {}
            memory = char_data.get("memory", {}) or {}

            # 把完整结构化数据存到 item.data
            item.data = {
                "role": char_data.get("role"),
                # soul
                "personality": soul.get("personality"),
                "speech_style": soul.get("speech_style"),
                "core_traits": soul.get("core_traits", []),
                "appearance": soul.get("appearance"),
                "habits": soul.get("habits"),
                "mannerisms": soul.get("mannerisms"),
                "interests": soul.get("interests"),
                # memory
                "background": memory.get("background"),
                "age": memory.get("age"),
                "gender": memory.get("gender"),
                "state": memory.get("state"),
                # relationships
                "relationships": char_data.get("relationships", []),
            }

            items.append(item)

        # 解析地点
        for loc_data in data.get("world", {}).get("locations", []):
            if not loc_data.get("name"):
                continue

            item = ExtractedItem()
            item.type = ItemType.LOCATION
            item.action = ItemAction.CREATE
            item.name = loc_data["name"]
            item.status = ItemStatus.CONFIRMED
            item.data = {
                "description": loc_data.get("description"),
                "characters_present": loc_data.get("characters_present", []),
            }
            items.append(item)

        # 解析事件
        for event_data in data.get("world", {}).get("events", []):
            if not event_data.get("description"):
                continue

            item = ExtractedItem()
            item.type = ItemType.EVENT
            item.action = ItemAction.CREATE
            item.name = event_data.get("id", "") or event_data.get("description", "")[:20]
            item.status = ItemStatus.CONFIRMED
            item.data = {
                "timestamp": event_data.get("timestamp"),
                "description": event_data.get("description"),
                "participants": event_data.get("participants", []),
                "outcome": event_data.get("outcome"),
            }
            items.append(item)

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
        """兜底提取：返回空列表，避免正则错误"""
        return []

    def _extract_names(self, text: str) -> list:
        """提取文本中提到的名字"""
        # 简单实现：提取引号内、冒号后的内容
        names = []

        # 提取"XXX说"、"XXX道"等对话格式中的名字
        speaker_pattern = re.compile(r'["\u201c\u201d]([^"\u201c\u201d]+)["\u201c\u201d]\s*[说问道叫喊]|([^\s，,。！]+)\s*[说问道叫喊]')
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
        """应用角色变更到书中

        第一轮已输出完整结构化数据，直接用于增量合并。
        """
        if self.book is None:
            return False

        # 同步角色卡格式
        if self.character_card_format == "new":
            self.book.set_character_card_format("new")

        # 第一轮输出的结构化数据
        char_data = item.data

        if item.action == ItemAction.CREATE:
            # 先检查角色是否已存在，已存在则当作UPDATE处理
            existing = self.book.get_character(item.name)
            if existing:
                self._merge_character_data(existing, char_data)
                self.book.save()
            else:
                # 不存在才创建新的
                char = CharacterCard(name=item.name, role=char_data.get('role') or '配角')
                self._merge_character_data(char, char_data)
                self.book.add_character(char)
                self.book.save()
            # 写入对话分支记忆
            if self.branch_manager:
                self._append_branch_memory(item)
            return True

        elif item.action == ItemAction.UPDATE:
            existing = self.book.get_character(item.name)
            if existing:
                self._merge_character_data(existing, char_data)
            else:
                # UPDATE但角色不存在，转为CREATE
                existing = CharacterCard(name=item.name, role=char_data.get('role') or '配角')
                self._merge_character_data(existing, char_data)
                self.book.add_character(existing)
            self.book.save()
            # 写入对话分支记忆
            if self.branch_manager:
                self._append_branch_memory(item)
            return True

        return False

    def _append_branch_memory(self, item: "ExtractedItem"):
        """从 ExtractedItem 提取 <memory> 格式的记忆块并写入分支文件"""
        if not item.name or not item.data:
            return

        char_data = item.data
        facts = []

        # 从 char_data 提取关键信息构建记忆
        if char_data.get('personality'):
            facts.append(f"性格：{char_data['personality']}")
        if char_data.get('state') and isinstance(char_data['state'], dict):
            state = char_data['state']
            if state.get('mood'):
                facts.append(f"情绪：{state['mood']}")
            if state.get('goal'):
                facts.append(f"目标：{state['goal']}")
        if char_data.get('relationships') and isinstance(char_data['relationships'], list):
            for rel in char_data['relationships']:
                if isinstance(rel, dict):
                    target = rel.get('target', '')
                    rtype = rel.get('type', '')
                    if target and rtype:
                        facts.append(f"与{target}的关系：{rtype}")
        if char_data.get('core_traits') and isinstance(char_data['core_traits'], list):
            traits = []
            for t in char_data['core_traits']:
                if isinstance(t, dict) and t.get('trait'):
                    traits.append(t['trait'])
            if traits:
                facts.append(f"特质：{'、'.join(traits[:3])}")

        if not facts:
            return

        # 格式参考 SillyTavern：- [角色名 — 简短描述]
        desc = "。".join(facts[:2])
        memory_block = f"- [{item.name} — {desc}]"
        self.branch_manager.append_memory(item.name, memory_block)

    def _merge_character_data(self, char: "CharacterCard", data: dict):
        """增量合并结构化数据到角色卡"""
        # 基础字段
        for field in ['role', 'age', 'gender', 'personality', 'background']:
            val = data.get(field)
            if val and str(val).strip():
                current = getattr(char, field, '') or ''
                val_str = str(val)
                if not current or len(val_str) > len(current):
                    setattr(char, field, val_str)

        # appearance 是 dict 或 string
        appearance = data.get('appearance', {})
        if isinstance(appearance, dict):
            parts = []
            for k, v in appearance.items():
                if k == 'signature_details' and isinstance(v, list):
                    parts.extend([d for d in v if d])
                elif v:
                    parts.append(str(v))
            if parts:
                current = char.appearance or ''
                new_val = '；'.join(parts)
                if not current or len(new_val) > len(current):
                    char.appearance = new_val
        elif appearance and str(appearance).strip():
            current = char.appearance or ''
            if not current or len(str(appearance)) > len(current):
                char.appearance = str(appearance)

        # speech_style
        speech = data.get('speech_style', {})
        if isinstance(speech, dict):
            parts = [str(v) for v in speech.values() if v and str(v).strip() != 'null']
            if parts:
                current = char.speech_style or ''
                new_val = '；'.join(parts)
                if not current or len(new_val) > len(current):
                    char.speech_style = new_val
        elif speech and str(speech).strip() and str(speech).strip() != 'null':
            current = char.speech_style or ''
            if not current or len(str(speech)) > len(current):
                char.speech_style = str(speech)

        # vocabulary -> char.vocabulary
        vocab = data.get('vocabulary', [])
        if vocab and isinstance(vocab, list):
            current = char.vocabulary or ''
            new_val = '；'.join([str(v) for v in vocab if v])
            if not current or len(new_val) > len(current):
                char.vocabulary = new_val

        # sentence_patterns
        patterns = data.get('sentence_patterns', [])
        if patterns and isinstance(patterns, list):
            current = char.sentence_patterns or ''
            new_val = '；'.join([str(p) for p in patterns if p])
            if not current or len(new_val) > len(current):
                char.sentence_patterns = new_val

        # dialogue_examples
        examples = data.get('dialogue_examples', [])
        if examples and isinstance(examples, list):
            existing_examples = char.dialogue_examples or []
            for ex in examples:
                if ex and ex not in existing_examples:
                    existing_examples.append(str(ex))
            char.dialogue_examples = existing_examples

        # relationships
        rels = data.get('relationships', [])
        if rels and isinstance(rels, list):
            from novel_agent.memory.character import Relationship
            for rel in rels:
                if not isinstance(rel, dict):
                    continue
                target = rel.get('target', '')
                if not target:
                    continue
                # 检查是否已存在该关系
                existing_rel = next((r for r in char.relationships if r.target == target), None)
                if existing_rel:
                    # 更新
                    for field in ['type', 'status', 'history']:
                        val = rel.get(field)
                        if val and str(val).strip():
                            setattr(existing_rel, field, str(val))
                else:
                    # 新增
                    char.relationships.append(Relationship(
                        target=str(target),
                        type=str(rel.get('type', '')),
                        status=str(rel.get('status', '')),
                        history=str(rel.get('history', '')),
                    ))

        # state
        state = data.get('state', {})
        if isinstance(state, dict):
            for field in ['location', 'mood', 'goal']:
                val = state.get(field)
                if val and str(val).strip() and str(val).strip() != 'null':
                    setattr(char.state, field, str(val))
            events = state.get('recent_events', [])
            if events and isinstance(events, list):
                existing = char.state.recent_events or []
                for ev in events:
                    if ev and str(ev) not in existing:
                        existing.append(str(ev))
                char.state.recent_events = existing

        # core_traits
        traits = data.get('core_traits', [])
        if traits and isinstance(traits, list):
            from novel_agent.memory.character import CoreTrait
            for t in traits:
                if not isinstance(t, dict):
                    continue
                trait_name = t.get('trait', '')
                if not trait_name:
                    continue
                example = t.get('example', '')
                existing_trait = next((et for et in char.core_traits if et.trait == trait_name), None)
                if existing_trait:
                    if example and not existing_trait.example:
                        existing_trait.example = str(example)
                else:
                    char.core_traits.append(CoreTrait(trait=str(trait_name), example=str(example) if example else ''))

        # habits / mannerisms / interests（新三要素 soul 层扩展）
        for field in ['habits', 'mannerisms', 'interests']:
            val = data.get(field)
            if val and str(val).strip():
                current = getattr(char, field, '') or ''
                if not current or len(str(val)) > len(current):
                    setattr(char, field, str(val))

    def _extract_character_fields(
        self,
        name: str,
        description: str,
        existing_data: dict | None = None
    ) -> dict:
        """从角色描述中提取字段（第二轮，Context极短）

        输入：角色现有信息 + 第一轮提取的description
        输出：只有新增或变化内容的字段（节省token，可控格式）

        Args:
            name: 角色名
            description: 第一轮提取的自然语言description
            existing_data: 角色现有信息（从book加载），用于告诉模型哪些已有
        """
        # 构建角色现有信息文本（给模型参考哪些已有）
        existing_text = "无" if not existing_data else ""
        if existing_data:
            lines = []
            for k, v in existing_data.items():
                if v and str(v).strip():
                    # background里的【key】格式拆开显示，更易读
                    if k == 'background' and '【' in str(v):
                        parts = []
                        import re
                        for match in re.finditer(r'【([^】]+)】([^【]+)', str(v)):
                            parts.append(f"{match.group(1)}={match.group(2)}")
                        if parts:
                            lines.append(f"  {k}: {'；'.join(parts)}")
                        else:
                            lines.append(f"  {k}: {v}")
                    else:
                        lines.append(f"  {k}: {v}")
            existing_text = "\n".join(lines) if lines else "无"

        prompt = f"""## 角色现有信息（来自角色卡）

{existing_text}

## 第一轮提取信息（来自原文）

{description if description.strip() else "(无description)"}

## 任务

对比「角色现有信息」和「第一轮提取信息」，只输出有**新增**或**更完整**的内容。
输出一个JSON对象，key是字段名，value是新内容。
如果某字段在提取信息中没有新增内容，写空字符串。

## 字段说明

- role: 主角/配角/反派/路人（已有角色默认可信，第一轮提及才更新）
- age: 年龄（从未提及写"未知"）
- gender: 性别（从未提及写"未知"）
- personality: 性格特点（一句话，如有新维度才更新）
- appearance: 外貌特征（新增细节才更新）
- background: 背景故事（新增事件才更新，【habits】【interests】等子字段分开写）
- speech_style: 语言风格（新增描述才更新）
- habits: 行为习惯（具体动作描写，从description中提取）
- mannerisms: 小动作/无意识习惯（具体动作描写）
- interests: 兴趣爱好（具体爱好）
- core_traits: 角色核心特质（2-3个词概括）
- relationships: 角色关系（格式：对方角色名-关系描述）

## 规则

- 只输出有实际新增信息的字段，其他全删
- 不要重复已有信息
- 不要编造信息
- 严格JSON格式，只返回一个对象，不要其他文字

输出："""

        try:
            response = self.provider.chat(
                [ChatMessage(role="user", content=prompt)],
                temperature=self.refine_temperature,
                max_tokens=self.refine_max_tokens,
            )
            import json
            content = response.content.strip()
            # 提取JSON（可能有```json wrapper）
            import re
            json_match = re.search(r'\{.*\}', content, re.DOTALL)
            if json_match:
                result = json.loads(json_match.group(0))
                # 过滤：只保留非空值
                return {k: v for k, v in result.items() if v and str(v).strip()}
            return {}
        except Exception:
            return {}

    def _apply_event(self, item: "ExtractedItem", context: "SessionContext") -> bool:
        """应用事件到书中"""
        if self.book is None:
            return False
        if self.book.world is None:
            self.book.init_world()

        data = item.data
        desc = data.get('description', '')
        if not desc:
            return False

        event = PlotEvent(
            id=f"event_{item.name[:20]}",
            timestamp=data.get('timestamp') or '未知时间',
            description=desc,
            participants=data.get('participants', []),
            outcome=data.get('outcome') or '',
        )
        self.book.world.add_event(event)
        self.book.save()
        return True

    def _apply_world_setting(self, item: "ExtractedItem", context: "SessionContext") -> bool:
        """应用世界设定（地点）到书中"""
        if self.book is None:
            return False
        if self.book.world is None:
            self.book.init_world()

        data = item.data
        desc = data.get('description', '')
        if not desc:
            return False

        # description可能是dict或string
        if isinstance(desc, dict):
            env = str(desc.get('environment', '')) if desc.get('environment') else ''
            atm = str(desc.get('atmosphere', '')) if desc.get('atmosphere') else ''
            feat = desc.get('features', '')
            if isinstance(feat, list):
                feat = '、'.join([str(f) for f in feat if f])
            else:
                feat = str(feat) if feat else ''
            parts = [p for p in [env, atm, feat] if p]
            desc_text = '；'.join(parts)
        else:
            desc_text = str(desc) if desc else ''

        location = Location(
            id=f"loc_{item.name[:20]}",
            name=item.name,
            description=desc_text,
            characters_present=data.get('characters_present', []),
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
                temperature=self.event_temperature,
                max_tokens=self.event_max_tokens,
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
                temperature=self.event_temperature,
                max_tokens=self.location_max_tokens,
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



