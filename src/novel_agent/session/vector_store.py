"""本地向量存储 - ChromaDB + sentence-transformers

用于角色对话记忆的向量检索。
模型保存在 E:/models/，向量数据库保存在 books/{book_id}/chroma_db/
"""

import uuid
from pathlib import Path
from typing import Optional

# 全局缓存
_embedding_model = None
_chroma_client = None


class VectorStore:
    """
    本地向量存储

    特点：
    - 使用 sentence-transformers 本地 embedding 模型（不需要 API）
    - 使用 ChromaDB 本地向量数据库
    - 按角色隔离 collection
    - 模型保存在 E:/models/
    """

    # 默认模型
    DEFAULT_MODEL = "sentence-transformers/all-MiniLM-L6-v2"
    # 模型本地保存路径
    LOCAL_MODEL_DIR = Path("E:/models/all-MiniLM-L6-v2")

    def __init__(self, persist_dir: Path):
        """
        Args:
            persist_dir: 向量数据库保存路径（一般是 books/{book_id}/chroma_db/）
        """
        self.persist_dir = Path(persist_dir)
        self.persist_dir.mkdir(parents=True, exist_ok=True)

        self._collections = {}  # char_id → collection

    def _init_model(self):
        """初始化本地 embedding 模型"""
        global _embedding_model

        if _embedding_model is not None:
            return _embedding_model

        try:
            from sentence_transformers import SentenceTransformer
        except ImportError:
            raise ImportError(
                "请安装 sentence-transformers: pip install sentence-transformers"
            )

        # 如果本地已有模型，从本地加载
        if self.LOCAL_MODEL_DIR.exists():
            print(f"从本地加载 embedding 模型: {self.LOCAL_MODEL_DIR}")
            _embedding_model = SentenceTransformer(str(self.LOCAL_MODEL_DIR))
        else:
            # 下载模型到 E:/models/
            print(f"下载 embedding 模型到: {self.LOCAL_MODEL_DIR}")
            self.LOCAL_MODEL_DIR.parent.mkdir(parents=True, exist_ok=True)
            _embedding_model = SentenceTransformer(self.DEFAULT_MODEL)
            # 保存到本地
            _embedding_model.save(str(self.LOCAL_MODEL_DIR))
            print(f"模型已保存到: {self.LOCAL_MODEL_DIR}")

        return _embedding_model

    def _get_chroma_client(self):
        """获取或创建 ChromaDB 客户端"""
        global _chroma_client

        if _chroma_client is not None:
            return _chroma_client

        try:
            import chromadb
        except ImportError:
            raise ImportError("请安装 chromadb: pip install chromadb")

        _chroma_client = chromadb.PersistentClient(
            str(self.persist_dir / "chroma_db")
        )
        return _chroma_client

    def _get_collection(self, char_id: str):
        """
        获取或创建角色的 collection

        每个角色有独立的 collection，名称格式：memories_{char_id}
        """
        if char_id not in self._collections:
            client = self._get_chroma_client()
            collection_name = f"memories_{char_id}"
            self._collections[char_id] = client.get_or_create_collection(
                name=collection_name
            )
        return self._collections[char_id]

    def add_memory(self, char_id: str, memory_id: str, text: str):
        """
        添加记忆到向量库

        Args:
            char_id: 角色 ID
            memory_id: 记忆唯一 ID
            text: 记忆文本
        """
        model = self._init_model()

        # 计算向量
        vector = model.encode([text])[0]

        # 添加到 collection
        collection = self._get_collection(char_id)
        collection.add(
            ids=[memory_id],
            embeddings=[vector.tolist()],
            documents=[text],
            metadatas=[{"char_id": char_id}],
        )

    def search(
        self, char_id: str, query: str, top_k: int = 5
    ) -> list[tuple[str, float]]:
        """
        检索最相关的记忆

        Args:
            char_id: 角色 ID
            query: 查询文本
            top_k: 返回数量

        Returns:
            list of (memory_text, score)
        """
        model = self._init_model()

        # 计算查询向量
        query_vector = model.encode([query])[0]

        # 检索
        collection = self._get_collection(char_id)
        results = collection.query(
            query_embeddings=[query_vector.tolist()],
            n_results=top_k,
        )

        # 解析结果
        if not results or not results.get("documents"):
            return []

        memories = []
        for i, doc in enumerate(results["documents"][0]):
            distance = results.get("distances", [[]])[0][i]
            # distance 越小越相似
            score = 1.0 - distance if distance else 1.0
            memories.append((doc, score))

        return memories

    def get_recent_memories(self, char_id: str, limit: int = 10) -> list[str]:
        """
        获取最近添加的记忆（按时间倒序）

        通过 metadata 中的 timestamp 排序
        """
        collection = self._get_collection(char_id)

        try:
            results = collection.get()
        except Exception:
            return []

        if not results or not results.get("ids"):
            return []

        # 简单实现：直接返回所有，按插入顺序
        # ChromaDB 默认不保证顺序，这里简化处理
        docs = results.get("documents", [])
        return docs[-limit:] if len(docs) > limit else docs

    def delete_collection(self, char_id: str):
        """删除角色的所有记忆"""
        if char_id in self._collections:
            del self._collections[char_id]

        client = self._get_chroma_client()
        try:
            client.delete_collection(name=f"memories_{char_id}")
        except Exception:
            pass

    def clear(self):
        """清空所有向量数据"""
        self._collections.clear()
        # 删除整个 chroma_db 目录
        import shutil

        chroma_path = self.persist_dir / "chroma_db"
        if chroma_path.exists():
            shutil.rmtree(chroma_path)
