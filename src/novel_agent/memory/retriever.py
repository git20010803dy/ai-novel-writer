"""记忆检索器 - 检索相关记忆"""

from typing import Optional

from novel_agent.memory.character import CharacterMemory, MemoryBlock


class MemoryRetriever:
    """记忆检索器"""
    
    def __init__(self, memory: CharacterMemory):
        self.memory = memory
    
    def retrieve(
        self,
        query: str,
        top_k: int = 5,
        chapter_context: Optional[str] = None,
    ) -> list[MemoryBlock]:
        """
        检索相关记忆
        
        Args:
            query: 检索查询（当前场景描述）
            top_k: 返回的记忆块数量
            chapter_context: 当前章节上下文
            
        Returns:
            相关记忆块列表
        """
        blocks = self.memory.blocks
        
        if not blocks:
            return []
        
        # 简单关键词匹配
        # TODO: 后续可以接入向量检索
        query_keywords = set(query.lower().split())
        
        scored_blocks = []
        for block in blocks:
            score = self._calculate_relevance(block, query, query_keywords, chapter_context)
            scored_blocks.append((score, block))
        
        # 按相关性排序
        scored_blocks.sort(key=lambda x: x[0], reverse=True)
        
        return [block for _, block in scored_blocks[:top_k]]
    
    def _calculate_relevance(
        self,
        block: MemoryBlock,
        query: str,
        query_keywords: set[str],
        chapter_context: Optional[str],
    ) -> float:
        """计算记忆块与查询的相关性"""
        score = 0.0
        
        content_lower = block.content.lower()
        
        # 关键词匹配
        for keyword in query_keywords:
            if keyword in content_lower:
                score += 1.0
        
        # 时间接近性（最近的记忆权重更高）
        # TODO: 实现时间衰减
        
        # 章节连续性（同一章节的记忆更相关）
        if chapter_context and block.chapter == chapter_context:
            score += 2.0
        
        return score
    
    def get_recent_memories(self, limit: int = 10) -> list[MemoryBlock]:
        """获取最近的记忆"""
        blocks = self.memory.blocks
        
        if not blocks:
            return []
        
        # 按日期倒序
        sorted_blocks = sorted(
            blocks,
            key=lambda b: b.date,
            reverse=True,
        )
        
        return sorted_blocks[:limit]
