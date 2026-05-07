"""剧情 Agent - 单个角色的剧情引擎"""

from dataclasses import dataclass, field
from typing import Optional, Callable, TYPE_CHECKING
from novel_agent.models.provider import BaseProvider, ChatMessage

if TYPE_CHECKING:
    from novel_agent.memory.character import CharacterCard, CharacterMemory


@dataclass
class AgentAction:
    """角色动作 - 无格式约束，直接保存完整描述"""
    speech: Optional[str]  # 从引号中提取的对话内容
    action: str             # 完整行动描述（包含对话+动作+内心独白）
    perception: str         # 对环境的感知


class PlotAgent:
    """
    剧情 Agent
    
    代表一个角色，在剧情世界中行动和互动。
    """
    
    def __init__(
        self,
        character: "CharacterCard",
        memory: "CharacterMemory",
        provider: BaseProvider,
        world_state: "PlotWorld",  # Forward reference
        agent_id: str = None,
        prompt_manager: Optional["PromptManager"] = None,
    ):
        """
        初始化剧情 Agent
        
        Args:
            character: 角色卡
            memory: 角色记忆
            provider: LLM Provider
            world_state: 世界状态
            agent_id: Agent ID (默认为角色名)
            prompt_manager: Prompt 管理器
        """
        self.character = character
        self.memory = memory
        self.provider = provider
        self.world_state = world_state
        self.agent_id = agent_id or character.name
        
        # Prompt 管理器
        if prompt_manager is None:
            from novel_agent.prompts import PromptManager
            prompt_manager = PromptManager.get_instance()
        self.prompt_manager = prompt_manager
        
        # Agent 的"思维"历史
        self.thought_history: list[str] = []
    
    def think_and_act(
        self,
        context: str,
        available_actions: list[str] = None,
        action_history: str = "",
    ) -> AgentAction:
        """
        思考并行动
        
        Args:
            context: 当前场景上下文
            available_actions: 可用动作列表
            action_history: 之前的行动记录（用于多角色上下文）
            
        Returns:
            AgentAction: 角色执行的动作
        """
        # 获取生成参数
        params = self.prompt_manager.get_generation_params("character_action")
        
        # 构建消息
        messages = self.prompt_manager.build_messages(
            "character_action",
            character_name=self.character.name,
            character_role=self.character.role,
            character_personality=self.character.personality,
            location=self.character.state.location,
            mood=self.character.state.mood,
            goal=self.character.state.goal,
            core_traits="\n".join(f"- {t.trait}: {t.example}" for t in self.character.core_traits),
            scene_description=context,
            current_time=self.world_state.current_time,
            nearby_characters=self._get_nearby_characters(),
            recent_events=self._get_recent_events_str(),
            action_history=action_history or "（这是第一回合，还没有之前的行动记录）",
        )
        
        # 调用 LLM（不传 max_tokens 让 LLM 自由输出）
        chat_kwargs = {
            "messages": [ChatMessage(**m) for m in messages],
            "temperature": params["temperature"],
        }
        if params["max_tokens"] is not None:
            chat_kwargs["max_tokens"] = params["max_tokens"]
        
        response = self.provider.chat(**chat_kwargs)
        
        if response.error:
            # 降级处理
            return AgentAction(
                speech=None,
                action="角色观察了一下周围的环境。",
                perception="",
            )
        
        # 解析响应
        action = self._parse_action(response.content)
        
        # 记录思维
        self.thought_history.append(f"{context} -> {action.action}")
        
        return action
    
    def _get_nearby_characters(self) -> str:
        """获取附近角色列表"""
        current_loc = self._get_current_location()
        if current_loc:
            others = [c for c in current_loc.characters_present if c != self.agent_id]
            if others:
                return ", ".join(others)
        return "无"
    
    def _get_recent_events_str(self) -> str:
        """获取最近事件字符串"""
        recent = self.world_state.get_recent_events(3)
        if not recent:
            return "无"
        return "\n".join(f"- {e.description}" for e in recent)
    
    def _get_current_location(self) -> Optional["Location"]:
        """获取当前位置"""
        from novel_agent.plot.world import Location
        
        for loc in self.world_state.locations.values():
            if self.agent_id in loc.characters_present:
                return loc
        return None
    
    def _parse_action(self, content: str) -> AgentAction:
        """解析 LLM 返回的动作 - 无格式约束
        
        直接返回完整内容，同时尝试从引号中提取对话。
        """
        import re
        
        full_content = content.strip()
        
        # 尝试从引号中提取对话
        dialogues = re.findall(r'"([^"]+)"', full_content)
        speech = dialogues[0] if dialogues else None
        
        return AgentAction(
            speech=speech,
            action=full_content,
            perception="",  # 让 LLM 自由描述感知，不单独提取
        )
    
    def update_state(self, **kwargs):
        """更新角色状态"""
        for key, value in kwargs.items():
            if hasattr(self.character.state, key):
                setattr(self.character.state, key, value)
