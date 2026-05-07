"""向量检索器 - 使用嵌入向量进行语义检索"""

import math
from typing import Optional
from dataclasses import dataclass

from novel_agent.memory.character import CharacterMemory, MemoryBlock
from novel_agent.models.provider import BaseProvider, ChatMessage


@dataclass
class ScoredBlock:
    """带分数的记忆块"""
    block: MemoryBlock
    score: float


class VectorMemoryRetriever:
    """
    向量记忆检索器
    
    使用嵌入向量进行语义检索，相比关键词匹配更准确。
    
    支持两种模式:
    1. 本地嵌入计算 (需要 embedding 模型支持)
    2. 使用 LLM 生成伪嵌入 (轻量级方案)
    """
    
    def __init__(
        self,
        memory: CharacterMemory,
        provider: Optional[BaseProvider] = None,
        embed_model: str = "ember",
    ):
        """
        初始化向量检索器
        
        Args:
            memory: 角色记忆
            provider: LLM Provider (用于生成嵌入)
            embed_model: 嵌入模型名称
        """
        self.memory = memory
        self.provider = provider
        self.embed_model = embed_model
        
        # 预计算的嵌入向量
        self._embeddings: dict[str, list[float]] = {}
    
    def index_blocks(self):
        """为所有记忆块建立索引"""
        for block in self.memory.blocks:
            if block.id not in self._embeddings:
                self._embeddings[block.id] = self._compute_embedding(block.content)
    
    def retrieve(
        self,
        query: str,
        top_k: int = 5,
        chapter_context: Optional[str] = None,
    ) -> list[MemoryBlock]:
        """
        检索相关记忆
        
        Args:
            query: 检索查询
            top_k: 返回数量
            chapter_context: 当前章节上下文
            
        Returns:
            相关记忆块列表
        """
        if not self.memory.blocks:
            return []
        
        # 为没有索引的记忆块建立索引
        self.index_blocks()
        
        # 计算查询向量
        query_vec = self._compute_embedding(query)
        
        # 计算所有记忆块的得分
        scored_blocks = []
        for block in self.memory.blocks:
            block_vec = self._embeddings.get(block.id)
            if block_vec is None:
                continue
            
            # 基础相似度
            similarity = self._cosine_similarity(query_vec, block_vec)
            
            # 章节权重加成
            if chapter_context and block.chapter == chapter_context:
                similarity *= 1.5  # 同章节 50% 加成
            
            # 时间衰减 (越新的记忆权重越高)
            # TODO: 实现时间衰减
            
            scored_blocks.append(ScoredBlock(block=block, score=similarity))
        
        # 按得分排序
        scored_blocks.sort(key=lambda x: x.score, reverse=True)
        
        return [sb.block for sb in scored_blocks[:top_k]]
    
    def _compute_embedding(self, text: str) -> list[float]:
        """
        计算文本的嵌入向量
        
        如果有 LLM Provider，使用它计算真实的嵌入。
        否则使用基于关键词的伪嵌入 (轻量级方案)。
        """
        if self.provider:
            return self._compute_llm_embedding(text)
        else:
            return self._compute_keyword_embedding(text)
    
    def _compute_llm_embedding(self, text: str) -> list[float]:
        """使用 LLM 计算嵌入"""
        try:
            # 构造一个特殊的 prompt，让 LLM 生成一个固定维度的"伪嵌入"
            # 这是一个轻量级方案，避免引入额外的 embedding 模型
            prompt = f"""分析以下文本，生成一个简短的语义描述向量。
文本: {text[:500]}

请用 10 个关键词描述这段文本的核心语义，每个关键词用 0-1 之间的数字表示相关度。
格式: 关键词1:0.8, 关键词2:0.6, ...

只输出格式化的数字，不要其他解释。"""
            
            response = self.provider.chat(
                messages=[ChatMessage(role="user", content=prompt)],
                temperature=0.1,
                max_tokens=200,
            )
            
            if response.error:
                return self._compute_keyword_embedding(text)
            
            return self._parse_embedding_response(response.content)
            
        except Exception:
            return self._compute_keyword_embedding(text)
    
    def _compute_keyword_embedding(self, text: str) -> list[float]:
        """
        基于关键词的伪嵌入
        
        将文本转换为关键词向量，用于计算相似度。
        这是一个轻量级方案，不需要额外的 embedding 模型。
        """
        # 提取关键词 (简单实现: 提取名词和动词)
        words = self._extract_keywords(text)
        
        # 创建词频向量 (维度 = 所有出现过的词)
        all_words = set()
        for block in self.memory.blocks:
            all_words.update(self._extract_keywords(block.content))
        
        if not all_words:
            return [0.0] * 100
        
        # 限制维度
        all_words = list(all_words)[:100]
        
        # 构建当前文本的向量
        vec = [0.0] * len(all_words)
        for i, word in enumerate(all_words):
            if word in words:
                vec[i] = words.count(word) / len(words)
        
        return vec
    
    def _extract_keywords(self, text: str) -> list[str]:
        """提取关键词 (简单实现)"""
        import re
        
        # 移除标点，转小写
        text = re.sub(r'[^\w\s]', ' ', text.lower())
        
        # 移除常见停用词
        stopwords = {'的', '了', '是', '在', '我', '有', '和', '就', '不', '人',
                     '都', '一', '一个', '上', '也', '很', '到', '说', '要', '去',
                     '你', '会', '着', '没有', '看', '好', '自己', '这', '那', '他',
                     '她', '它', '们', '这个', '那个', '什么', '怎么', '为什么'}
        
        words = text.split()
        return [w for w in words if len(w) > 1 and w not in stopwords]
    
    def _parse_embedding_response(self, content: str) -> list[float]:
        """解析 LLM 返回的嵌入响应"""
        import re
        
        # 尝试解析 "关键词:0.8, 关键词2:0.6" 格式
        pattern = r'(\w+):([\d.]+)'
        matches = re.findall(pattern, content)
        
        if not matches:
            return [0.0] * 100
        
        # 归一化为向量
        keywords = [m[0] for m in matches]
        values = [float(m[1]) for m in matches]
        
        # 确保向量长度为 100
        while len(values) < 100:
            values.append(0.0)
        
        return values[:100]
    
    def _cosine_similarity(self, vec1: list[float], vec2: list[float]) -> float:
        """计算余弦相似度"""
        if not vec1 or not vec2:
            return 0.0
        
        dot_product = sum(a * b for a, b in zip(vec1, vec2))
        norm1 = math.sqrt(sum(a * a for a in vec1))
        norm2 = math.sqrt(sum(b * b for b in vec2))
        
        if norm1 == 0 or norm2 == 0:
            return 0.0
        
        return dot_product / (norm1 * norm2)


class HybridRetriever:
    """
    混合检索器
    
    结合向量检索和关键词检索的结果。
    """
    
    def __init__(
        self,
        memory: CharacterMemory,
        provider: Optional[BaseProvider] = None,
        vector_weight: float = 0.7,
        keyword_weight: float = 0.3,
    ):
        self.memory = memory
        self.vector_retriever = VectorMemoryRetriever(memory, provider)
        self.vector_weight = vector_weight
        self.keyword_weight = keyword_weight
        
        # 也需要传统的关键词检索器
        from novel_agent.memory.retriever import MemoryRetriever
        self.keyword_retriever = MemoryRetriever(memory)
    
    def retrieve(
        self,
        query: str,
        top_k: int = 5,
        chapter_context: Optional[str] = None,
    ) -> list[MemoryBlock]:
        """
        混合检索
        
        结合向量检索和关键词检索的结果。
        """
        # 向量检索
        vector_results = self.vector_retriever.retrieve(
            query, top_k * 2, chapter_context
        )
        
        # 关键词检索
        keyword_results = self.keyword_retriever.retrieve(
            query, top_k * 2, chapter_context
        )
        
        # 合并结果
        seen_ids = set()
        merged = []
        
        # 先添加向量检索结果
        for block in vector_results:
            if block.id not in seen_ids:
                merged.append((block, self.vector_weight))
                seen_ids.add(block.id)
        
        # 再添加关键词检索结果 (给予较低权重)
        for block in keyword_results:
            if block.id not in seen_ids:
                merged.append((block, self.keyword_weight))
                seen_ids.add(block.id)
        
        # 按权重排序
        merged.sort(key=lambda x: x[1], reverse=True)
        
        return [block for block, _ in merged[:top_k]]
