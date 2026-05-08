"""对话分支管理器 - 管理角色对话记忆（参考 SillyTavern Data Bank）

对话记忆存储在 data/books/{book_id}/dialogue_branches/{char_id}_branch.md
格式参考 SillyTavern CharMemory 扩展：
<memory>
- [角色, 其他人物 — 简短描述]
  详细描述...
</memory>
"""

import re
from pathlib import Path
from typing import Optional


class BranchManager:
    """对话分支管理器"""

    def __init__(self, book_path: Path):
        self.book_path = Path(book_path)
        self.branch_dir = self.book_path / "dialogue_branches"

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

    def append_memory(self, char_id: str, memory_block: str):
        """
        追加新记忆到分支文件

        Args:
            char_id: 角色ID
            memory_block: 记忆块，格式如：
                - [角色, 其他人物 — 简短描述]
                  详细描述...
        """
        if not memory_block.strip():
            return

        self.ensure_branch_dir()
        path = self.get_branch_path(char_id)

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
