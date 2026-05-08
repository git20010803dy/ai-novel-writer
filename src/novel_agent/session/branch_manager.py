"""对话分支管理器 - 管理角色对话记忆（参考 SillyTavern Data Bank）

对话记忆存储在 data/books/{book_id}/dialogue_branches/{char_id}_branch.md
格式参考 SillyTavern CharMemory 扩展：
<memory>
- [角色, 其他人物 — 简短描述]
  详细描述...
</memory>

支持向量检索（可选）：
- 使用 VectorStore 存储向量
- 检索时返回最相关的记忆
"""

import re
import uuid
from pathlib import Path
from typing import Optional, TYPE_CHECKING

if TYPE_CHECKING:
    from novel_agent.session.vector_store import VectorStore


class BranchManager:
    """对话分支管理器"""

    def __init__(self, book_path: Path, vector_store: "VectorStore" = None):
        """
        Args:
            book_path: 书籍路径
            vector_store: 向量存储（可选，用于语义检索）
        """
        self.book_path = Path(book_path)
        self.branch_dir = self.book_path / "dialogue_branches"
        self.vector_store = vector_store

    def ensure_branch_dir(self):
        """确保分支目录存在"""
        self.branch_dir.mkdir(parents=True, exist_ok=True)

    def get_branch_path(self, char_id: str) -> Path:
        """获取分支文件路径"""
        return self.branch_dir / f"{char_id}_branch.md"

    def load_memories(self, char_id: str) -> str:
        """
        加载角色的对话记忆
        返回 <memory>...</memory> 块内容，不包含标签本身
        """
        path = self.get_branch_path(char_id)
        if not path.exists():
            return ""

        content = path.read_text(encoding="utf-8")
        # 提取 <memory>...</memory> 块
        match = re.search(r"<memory>(.*?)</memory>", content, re.DOTALL)
        if match:
            return match.group(1).strip()
        return ""

    def get_all_memories(self, char_id: str) -> str:
        """获取角色的所有对话记忆（包含标签，用于注入prompt）"""
        memories = self.load_memories(char_id)
        if not memories:
            return ""
        return f"<memory>\n{memories}\n</memory>"

    def append_memory(
        self,
        char_id: str,
        memory_block: str,
        memory_id: str = None,
        skip_vector: bool = False,
    ):
        """
        追加新记忆到分支文件

        Args:
            char_id: 角色ID
            memory_block: 记忆块，格式如：
                - [角色, 其他人物 — 简短描述]
                  详细描述...
            memory_id: 记忆唯一ID（用于向量检索）
            skip_vector: 是否跳过向量存储（True=只写文件，False=同时写向量）
        """
        if not memory_block.strip():
            return

        self.ensure_branch_dir()
        path = self.get_branch_path(char_id)

        # 生成 memory_id
        if memory_id is None:
            memory_id = str(uuid.uuid4())[:8]

        # 写入文件
        if path.exists():
            content = path.read_text(encoding="utf-8")
            # 检查是否已有 </memory> 结束标签
            if "</memory>" in content:
                # 在 </memory> 前插入新内容
                content = content.replace(
                    "</memory>", f"{memory_block}\n</memory>"
                )
            else:
                # 没有结束标签，可能是旧格式，追加新标签
                content = f"{content}\n{memory_block}\n</memory>"
        else:
            # 新建文件
            content = f"<memory>\n{memory_block}\n</memory>"

        path.write_text(content, encoding="utf-8")

        # 写入向量库
        if self.vector_store and not skip_vector:
            # 提取纯文本用于检索
            text_for_search = self._extract_searchable_text(memory_block)
            if text_for_search:
                self.vector_store.add_memory(char_id, memory_id, text_for_search)

    def _extract_searchable_text(self, memory_block: str) -> str:
        """
        从 memory_block 提取用于向量检索的纯文本

        格式：- [角色, 他人 — 简短描述]\n  详细描述...
        返回：简短描述。详细描述
        """
        lines = memory_block.strip().split("\n")
        if not lines:
            return ""

        parts = []
        for line in lines:
            line = line.strip()
            if line.startswith("-"):
                # 提取 [...] 中的内容
                match = re.search(r"\[([^\]]+)\]", line)
                if match:
                    parts.append(match.group(1))
            elif line.startswith("  ") or line.startswith("-"):
                # 详细描述
                text = line.lstrip("- ").strip()
                if text:
                    parts.append(text)

        return "。".join(parts)

    def create_branch(self, char_id: str):
        """创建空白的分支文件"""
        self.ensure_branch_dir()
        path = self.get_branch_path(char_id)
        if not path.exists():
            path.write_text("<memory>\n</memory>", encoding="utf-8")

    def get_or_create_branch(self, char_id: str) -> str:
        """获取或创建分支文件路径"""
        self.ensure_branch_dir()
        path = self.get_branch_path(char_id)
        if not path.exists():
            path.write_text("<memory>\n</memory>", encoding="utf-8")
        return path

    def branch_exists(self, char_id: str) -> bool:
        """检查分支文件是否存在"""
        return self.get_branch_path(char_id).exists()

    def get_all_char_ids(self) -> list[str]:
        """获取所有已有分支的角色ID列表"""
        if not self.branch_dir.exists():
            return []
        return [
            p.stem.replace("_branch", "")
            for p in self.branch_dir.glob("*_branch.md")
        ]

    def get_relevant_memories(
        self, char_id: str, query: str = None, top_k: int = 5
    ) -> str:
        """
        获取相关记忆

        Args:
            char_id: 角色ID
            query: 查询文本（用于向量检索）
            top_k: 返回数量

        Returns:
            记忆文本（格式化的，用于注入 prompt）
        """
        # 如果有 query 且有向量存储，用向量检索
        if query and self.vector_store:
            results = self.vector_store.search(char_id, query, top_k)
            if results:
                # 格式化为可读文本
                memory_parts = []
                for text, score in results:
                    memory_parts.append(f"- {text}")
                return "\n".join(memory_parts)

        # 否则返回全部
        return self.get_all_memories(char_id)

    def get_memories_for_injection(
        self, char_id: str, current_situation: str = None, limit: int = 5
    ) -> str:
        """
        获取用于注入 prompt 的记忆

        如果有当前情境描述，用向量检索最相关的
        否则返回最近的记忆

        Args:
            char_id: 角色ID
            current_situation: 当前情境描述（如"在白桦林散步"）
            limit: 最大返回数量

        Returns:
            格式化的记忆文本
        """
        if current_situation and self.vector_store:
            # 向量检索
            results = self.vector_store.search(char_id, current_situation, limit)
            if results:
                memory_parts = []
                for text, score in results:
                    memory_parts.append(f"- {text}")
                return "\n".join(memory_parts)

        # 返回全部或最近的
        return self.get_all_memories(char_id)
