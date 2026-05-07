"""剧情引擎 - 多角色剧情编排"""

from dataclasses import dataclass
from typing import Optional, Callable
from pathlib import Path

from novel_agent.plot.agent import PlotAgent, AgentAction
from novel_agent.plot.world import PlotWorld, PlotEvent, Location, WorldEvent
from novel_agent.models.provider import BaseProvider, ChatMessage
from novel_agent.memory.character import CharacterCard, CharacterMemory


@dataclass
class SceneResult:
    """场景结果"""
    scene_description: str
    actions: list[tuple[str, AgentAction]]  # (agent_id, action)
    world_events: list[WorldEvent]  # 世界事件（环境变化）
    new_events: list[PlotEvent]  # 角色行动产生的事件
    narrative: str  # 生成的叙述文本


class PlotEngine:
    """
    剧情引擎
    
    编排多个角色 Agent 在共享世界中互动，
    生成自然的剧情发展。
    
    使用方式:
    1. 创建 PlotEngine
    2. 添加角色 Agents
    3. 运行场景
    """
    
    def __init__(
        self,
        world: PlotWorld,
        provider: BaseProvider,
        project_dir: Optional[Path] = None,
        prompt_manager: Optional["PromptManager"] = None,
    ):
        """
        初始化剧情引擎
        
        Args:
            world: 剧情世界
            provider: LLM Provider
            project_dir: 项目目录 (用于保存剧情记录)
            prompt_manager: Prompt 管理器
        """
        self.world = world
        self.provider = provider
        self.project_dir = project_dir
        
        # Prompt 管理器
        if prompt_manager is None:
            from novel_agent.prompts import PromptManager
            prompt_manager = PromptManager.get_instance()
        self.prompt_manager = prompt_manager
        
        # 角色 Agents
        self.agents: dict[str, PlotAgent] = {}
        
        # 剧情记录
        self.scene_history: list[SceneResult] = []
    
    def add_character(
        self,
        character: CharacterCard,
        memory: CharacterMemory,
        start_location: str = None,
    ) -> PlotAgent:
        """
        添加角色到剧情
        
        Args:
            character: 角色卡
            memory: 角色记忆
            start_location: 起始地点 ID
            
        Returns:
            创建的 PlotAgent
        """
        agent = PlotAgent(
            character=character,
            memory=memory,
            provider=self.provider,
            world_state=self.world,
            agent_id=character.name,
        )
        
        self.agents[character.name] = agent
        
        # 如果指定了起始地点，移动角色到那里
        if start_location:
            self.world.move_character(character.name, start_location)
        
        return agent
    
    def run_scene(
        self,
        scene_description: str,
        max_turns: int = 5,
        on_turn: Optional[Callable[[str, AgentAction], None]] = None,
    ) -> SceneResult:
        """
        运行一个场景
        
        Args:
            scene_description: 场景描述
            max_turns: 最大回合数
            on_turn: 每回合回调函数 (agent_id, action) -> None
            
        Returns:
            SceneResult: 场景结果
        """
        actions: list[tuple[str, AgentAction]] = []
        new_events: list[PlotEvent] = []
        world_events: list[WorldEvent] = []
        
        # 构建场景上下文
        context = self._build_scene_context(scene_description)
        
        # 收集所有在场的角色
        active_agents = self._get_active_agents()
        
        if not active_agents:
            return SceneResult(
                scene_description=scene_description,
                actions=[],
                world_events=[],
                new_events=[],
                narrative="场景中没有任何角色在场。",
            )
        
        # 每个角色轮流行动
        for turn in range(max_turns):
            # 生成世界事件（环境变化）
            chars_present = list(active_agents.keys())
            new_world_events = self.world.generate_world_events(turn, chars_present)
            for we in new_world_events:
                world_events.append(we)
                # 如果是时间变化，更新世界时间
                if we.event_type == "time_change":
                    self.world.current_time = we.description
            
            # 构建世界事件描述（加入上下文）
            world_events_str = ""
            if world_events:
                world_events_str = "\n\n【环境变化】" + "\n".join(f"- {e.description}" for e in world_events[-3:])
            
            # 构建当前回合的行动历史
            turn_actions_str = "\n".join(
                f"- {aid}: {act.action}"
                for aid, act in actions
            )
            
            for agent_id, agent in active_agents.items():
                # 获取当前场景上下文 + 世界事件
                turn_context = f"{context}{world_events_str}\n\n[回合 {turn + 1}]"
                
                # 角色思考和行动（传递之前的行动记录）
                action = agent.think_and_act(
                    turn_context,
                    action_history=turn_actions_str,
                )
                actions.append((agent_id, action))
                
                # 触发回调
                if on_turn:
                    on_turn(agent_id, action)
                
                # 处理动作
                self._process_action(agent_id, action, new_events)
        
        # 生成场景叙述
        narrative = self._generate_narrative(scene_description, actions)
        
        result = SceneResult(
            scene_description=scene_description,
            actions=actions,
            world_events=world_events,
            new_events=new_events,
            narrative=narrative,
        )
        
        self.scene_history.append(result)
        
        # 保存事件
        for event in new_events:
            self.world.add_event(event)
        self.world.save()
        
        return result
    
    def _build_scene_context(self, scene_description: str) -> str:
        """构建场景上下文"""
        context_parts = [
            f"场景: {scene_description}",
            f"时间: {self.world.current_time}",
            "",
            "在场人物:",
        ]
        
        # 收集所有在场的角色
        characters_present = set()
        for loc in self.world.locations.values():
            for char_id in loc.characters_present:
                if char_id in self.agents:
                    characters_present.add(char_id)
                    context_parts.append(f"- {char_id} (在 {loc.name})")
        
        if not characters_present:
            context_parts.append("(无)")
        
        return "\n".join(context_parts)
    
    def _get_active_agents(self) -> dict[str, PlotAgent]:
        """获取活跃的 Agents"""
        return dict(self.agents)
    
    def _process_action(
        self,
        agent_id: str,
        action: AgentAction,
        new_events: list[PlotEvent],
    ):
        """处理角色动作 - 简化版，只要有对话就记录"""
        # 如果有对话内容，记录事件
        if action.speech:
            event = PlotEvent(
                id=f"event_{len(self.world.events) + 1}",
                timestamp=self.world.current_time,
                description=f"{agent_id}: {action.speech[:100]}",
                participants=[agent_id],
            )
            new_events.append(event)
    
    def _extract_location(self, description: str) -> Optional[str]:
        """从描述中提取位置"""
        # 简单实现：查找世界中的地点名
        for loc_id, loc in self.world.locations.items():
            if loc.name in description:
                return loc_id
        return None
    
    def _generate_narrative(
        self,
        scene_description: str,
        actions: list[tuple[str, AgentAction]],
    ) -> str:
        """生成场景叙述"""
        # 获取生成参数
        params = self.prompt_manager.get_generation_params("narrative_generation")
        
        # 构建行动历史
        action_history = "\n".join(
            f"- {agent_id}: {action.action}"
            for agent_id, action in actions
        )
        
        # 构建消息
        messages = self.prompt_manager.build_messages(
            "narrative_generation",
            scene_description=scene_description,
            action_history=action_history,
        )
        
        response = self.provider.chat(
            messages=[ChatMessage(**m) for m in messages],
            temperature=params["temperature"],
            **( {"max_tokens": params["max_tokens"]} if params["max_tokens"] else {} ),
        )
        
        if response.error:
            return f"场景 {scene_description} 正在进行中..."
        
        return response.content
    
    def save_narrative(self, output_file: Optional[Path] = None) -> Path:
        """
        保存剧情记录
        
        Args:
            output_file: 输出文件路径
            
        Returns:
            保存的文件路径
        """
        if output_file is None:
            output_file = self.project_dir / "narrative" / "story.md"
        
        output_file.parent.mkdir(parents=True, exist_ok=True)
        
        lines = [
            "# 剧情记录",
            "",
            f"时间线位置: {self.world.current_time}",
            "",
        ]
        
        for i, result in enumerate(self.scene_history, 1):
            lines.append(f"## 场景 {i}")
            lines.append(f"**场景**: {result.scene_description}")
            lines.append("")
            lines.append("**行动记录:**")
            for agent_id, action in result.actions:
                lines.append(f"- {agent_id}: {action.action}")
            lines.append("")
            lines.append("**叙述:**")
            lines.append(result.narrative)
            lines.append("")
            lines.append("---")
            lines.append("")
        
        output_file.write_text("\n".join(lines), encoding="utf-8")
        
        return output_file
