"""测试 Memory 模块"""

import pytest
import tempfile
from pathlib import Path

from novel_agent.memory.character import (
    CharacterCard,
    CharacterMemory,
    MemoryBlock,
    Relationship,
    CharacterState,
)


class TestCharacterCard:
    def test_create_character(self):
        char = CharacterCard(
            name="测试角色",
            role="主角",
            age="25",
            gender="男",
            personality="性格内向但勇敢",
        )
        
        assert char.name == "测试角色"
        assert char.role == "主角"
        assert char.age == "25"
        assert char.gender == "男"
    
    def test_to_dict(self):
        char = CharacterCard(
            name="测试角色",
            role="主角",
            personality="勇敢",
        )
        
        data = char.to_dict()
        
        assert data["name"] == "测试角色"
        assert data["role"] == "主角"
        assert data["base"]["personality"] == "勇敢"


class TestMemoryBlock:
    def test_create_block(self):
        block = MemoryBlock(
            id="test-001",
            date="2026-05-05",
            chapter="第1章",
            content="- 测试记忆1\n- 测试记忆2",
        )
        
        assert block.id == "test-001"
        assert block.chapter == "第1章"
        assert "测试记忆1" in block.content


class TestCharacterMemory:
    def test_add_block(self):
        memory = CharacterMemory("测试角色")
        
        block = MemoryBlock(
            id="test-001",
            date="2026-05-05",
            chapter="第1章",
            content="- 测试记忆",
        )
        
        memory.add_block(block)
        
        assert len(memory.blocks) == 1
        assert memory.blocks[0].id == "test-001"
    
    def test_get_all_content(self):
        memory = CharacterMemory("测试角色")
        
        memory.add_block(MemoryBlock(
            id="1",
            date="2026-05-05",
            chapter="第1章",
            content="记忆内容1",
        ))
        
        memory.add_block(MemoryBlock(
            id="2",
            date="2026-05-06",
            chapter="第2章",
            content="记忆内容2",
        ))
        
        content = memory.get_all_content()
        
        assert "记忆内容1" in content
        assert "记忆内容2" in content
