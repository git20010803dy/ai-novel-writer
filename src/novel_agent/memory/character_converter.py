"""角色卡格式转换器：legacy yaml → 新三文件 soul/memory/relationships

这个转换器在 Book.save() 之后调用，将旧的单文件角色卡转换为新三文件结构。
向后兼容：仍保留旧 yaml 文件，新增 relationships/ 目录。
"""

from pathlib import Path
from typing import Optional
import yaml

from novel_agent.memory.character import CharacterCard


def convert_character_to_new_format(char: CharacterCard, char_dir: Path) -> bool:
    """
    将 CharacterCard 转换为新三文件结构并写入磁盘。

    Args:
        char: CharacterCard 实例（已在内存中完成合并）
        char_dir: 角色目录路径（characters/{name}/）

    Returns:
        是否成功
    """
    char_dir = Path(char_dir)
    char_dir.mkdir(parents=True, exist_ok=True)

    # 1. 写 soul.yaml
    _write_soul(char, char_dir / "soul.yaml")

    # 2. 写 memory.yaml
    _write_memory(char, char_dir / "memory.yaml")

    # 3. 写 relationships/ 目录
    _write_relationships(char, char_dir / "relationships")

    return True


def _write_soul(char: CharacterCard, path: Path):
    """写 soul.yaml（人格核心）"""
    data = {
        "name": char.name,
        "role": char.role,
        "personality": char.personality,
        "speech_style": char.speech_style,
        "core_traits": [
            {"trait": t.trait, "example": t.example}
            for t in char.core_traits
        ] if char.core_traits else [],
        "appearance": char.appearance,
        "habits": char.habits,
        "mannerisms": char.mannerisms,
        "interests": char.interests,
    }
    # 只写有内容的字段
    data = {k: v for k, v in data.items() if v or (isinstance(v, list) and v)}
    with open(path, "w", encoding="utf-8") as f:
        yaml.dump(data, f, allow_unicode=True, default_flow_style=False)


def _write_memory(char: CharacterCard, path: Path):
    """写 memory.yaml（动态记忆）"""
    data = {
        "name": char.name,
        "background": char.background,
        "age": char.age,
        "gender": char.gender,
        "state": {
            "location": char.state.location,
            "mood": char.state.mood,
            "goal": char.state.goal,
            "recent_events": char.state.recent_events or [],
        },
    }
    # 只写有内容的字段
    data = {k: v for k, v in data.items() if v}
    with open(path, "w", encoding="utf-8") as f:
        yaml.dump(data, f, allow_unicode=True, default_flow_style=False)


def _write_relationships(char: CharacterCard, rel_dir: Path):
    """写 relationships/ 目录（每个关系一个文件）"""
    rel_dir = Path(rel_dir)
    rel_dir.mkdir(parents=True, exist_ok=True)

    # 先清空目录（删掉不存在于当前角色卡中的关系文件）
    if rel_dir.exists():
        for f in rel_dir.glob("*.yaml"):
            f.unlink()

    for rel in char.relationships:
        rel_file = rel_dir / f"{rel.target}.yaml"
        data = {
            "target": rel.target,
            "type": rel.type,
            "status": rel.status,
            "history": rel.history,
        }
        with open(rel_file, "w", encoding="utf-8") as f:
            yaml.dump(data, f, allow_unicode=True, default_flow_style=False)


def load_character_from_new_format(char_dir: Path) -> Optional[CharacterCard]:
    """
    从新三文件结构加载 CharacterCard。

    Args:
        char_dir: 角色目录路径（characters/{name}/）

    Returns:
        CharacterCard 实例，加载失败返回 None
    """
    char_dir = Path(char_dir)
    soul_file = char_dir / "soul.yaml"
    memory_file = char_dir / "memory.yaml"

    if not soul_file.exists() and not memory_file.exists():
        return None

    # 读取 soul.yaml
    soul_data = {}
    if soul_file.exists():
        with open(soul_file, "r", encoding="utf-8") as f:
            soul_data = yaml.safe_load(f) or {}

    # 读取 memory.yaml
    memory_data = {}
    if memory_file.exists():
        with open(memory_file, "r", encoding="utf-8") as f:
            memory_data = yaml.safe_load(f) or {}

    # 读取 relationships/
    rel_dir = char_dir / "relationships"
    relationships = []
    if rel_dir.exists():
        for rel_file in rel_dir.glob("*.yaml"):
            with open(rel_file, "r", encoding="utf-8") as f:
                rel_data = yaml.safe_load(f) or {}
                if rel_data.get("target"):
                    from novel_agent.memory.character import Relationship
                    relationships.append(Relationship(
                        target=rel_data.get("target", ""),
                        type=rel_data.get("type", ""),
                        status=rel_data.get("status", ""),
                        history=rel_data.get("history", ""),
                    ))

    # 合并 soul + memory → CharacterCard
    from novel_agent.memory.character import CharacterState

    state_data = memory_data.get("state", {})
    state = CharacterState(
        location=state_data.get("location", "未知") if isinstance(state_data, dict) else "未知",
        mood=state_data.get("mood", "未知") if isinstance(state_data, dict) else "未知",
        goal=state_data.get("goal", "未知") if isinstance(state_data, dict) else "未知",
        recent_events=state_data.get("recent_events", []) if isinstance(state_data, dict) else [],
    )

    core_traits = []
    for t in soul_data.get("core_traits", []):
        if isinstance(t, dict) and t.get("trait"):
            from novel_agent.memory.character import CoreTrait
            core_traits.append(CoreTrait(
                trait=t.get("trait", ""),
                example=t.get("example", ""),
            ))

    char = CharacterCard(
        name=soul_data.get("name", memory_data.get("name", "")),
        role=soul_data.get("role", "配角"),
        personality=soul_data.get("personality", ""),
        speech_style=soul_data.get("speech_style", ""),
        appearance=soul_data.get("appearance", ""),
        habits=soul_data.get("habits", ""),
        mannerisms=soul_data.get("mannerisms", ""),
        interests=soul_data.get("interests", ""),
        background=memory_data.get("background", ""),
        age=memory_data.get("age", "?"),
        gender=memory_data.get("gender", "?"),
        state=state,
        core_traits=core_traits,
        relationships=relationships,
    )

    return char
