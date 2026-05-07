"""章节管理系统 - 支持版本控制"""

import uuid
import difflib
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Optional
import yaml


@dataclass
class ChapterVersion:
    """章节版本"""
    version_id: str
    version_number: int
    content: str
    created_at: str = field(default_factory=lambda: datetime.now().isoformat())
    summary: str = ""  # 本版本改动摘要
    word_count: int = 0


@dataclass 
class ChapterMetadata:
    """章节元信息"""
    chapter_id: str
    title: str
    chapter_number: int  # 章节序号
    overview: str = ""  # 章节大纲
    point_of_view: str = ""  # 视角角色
    status: str = "draft"  # draft/completed/revised/abandoned
    volume_id: str = ""  # 所属卷/部
    tags: list[str] = field(default_factory=list)
    created_at: str = field(default_factory=lambda: datetime.now().isoformat())
    updated_at: str = field(default_factory=lambda: datetime.now().isoformat())


@dataclass
class Chapter:
    """章节 - 包含元数据、多版本内容和版本历史"""
    
    metadata: ChapterMetadata
    versions: list[ChapterVersion] = field(default_factory=list)
    
    # 关联
    prev_chapter_id: str = ""  # 上章ID
    next_chapter_id: str = ""  # 下章ID
    scene_ids: list[str] = field(default_factory=list)  # 关联场景ID
    
    @classmethod
    def create(
        cls,
        title: str,
        chapter_number: int,
        overview: str = "",
        point_of_view: str = "",
    ) -> "Chapter":
        """创建新章节"""
        return cls(
            metadata=ChapterMetadata(
                chapter_id=str(uuid.uuid4())[:8],
                title=title,
                chapter_number=chapter_number,
                overview=overview,
                point_of_view=point_of_view,
            )
        )
    
    @classmethod
    def from_yaml(cls, path: Path) -> "Chapter":
        """从YAML加载章节"""
        with open(path, "r", encoding="utf-8") as f:
            data = yaml.safe_load(f)
        
        metadata = ChapterMetadata(**data["metadata"])
        
        versions = []
        if "versions" in data:
            for v in data["versions"]:
                # 加载版本正文
                version_path = path.parent / f"chapter_{metadata.chapter_id}_v{v['version_number']}.md"
                content = ""
                if version_path.exists():
                    content = version_path.read_text(encoding="utf-8")
                versions.append(ChapterVersion(
                    version_id=v["version_id"],
                    version_number=v["version_number"],
                    content=content,
                    created_at=v.get("created_at", ""),
                    summary=v.get("summary", ""),
                    word_count=v.get("word_count", len(content)),
                ))
        
        chapter = cls(
            metadata=metadata,
            versions=versions,
            prev_chapter_id=data.get("prev_chapter_id", ""),
            next_chapter_id=data.get("next_chapter_id", ""),
            scene_ids=data.get("scene_ids", []),
        )
        chapter._path = path.parent / "chapters"
        return chapter
    
    def save(self, path: Optional[Path] = None):
        """保存章节到YAML"""
        save_path = path or getattr(self, '_path', None)
        if not save_path:
            raise ValueError("No path specified for saving")
        
        save_path.mkdir(parents=True, exist_ok=True)
        
        # 保存元数据
        meta_data = {
            "metadata": {
                "chapter_id": self.metadata.chapter_id,
                "title": self.metadata.title,
                "chapter_number": self.metadata.chapter_number,
                "overview": self.metadata.overview,
                "point_of_view": self.metadata.point_of_view,
                "status": self.metadata.status,
                "volume_id": self.metadata.volume_id,
                "tags": self.metadata.tags,
                "created_at": self.metadata.created_at,
                "updated_at": datetime.now().isoformat(),
            },
            "versions": [
                {
                    "version_id": v.version_id,
                    "version_number": v.version_number,
                    "created_at": v.created_at,
                    "summary": v.summary,
                    "word_count": v.word_count,
                }
                for v in self.versions
            ],
            "prev_chapter_id": self.prev_chapter_id,
            "next_chapter_id": self.next_chapter_id,
            "scene_ids": self.scene_ids,
        }
        
        # 写入YAML
        yaml_path = save_path / f"chapter_{self.metadata.chapter_id}.yaml"
        with open(yaml_path, "w", encoding="utf-8") as f:
            yaml.dump(meta_data, f, allow_unicode=True, default_flow_style=False)
        
        # 保存各版本正文
        for v in self.versions:
            version_path = save_path / f"chapter_{self.metadata.chapter_id}_v{v.version_number}.md"
            version_path.write_text(v.content, encoding="utf-8")
        
        self._path = save_path
    
    @property
    def current_version(self) -> Optional[ChapterVersion]:
        """获取最新版本"""
        if not self.versions:
            return None
        return max(self.versions, key=lambda v: v.version_number)
    
    @property
    def current_content(self) -> str:
        """获取最新版本正文"""
        v = self.current_version
        return v.content if v else ""
    
    def add_version(
        self,
        content: str,
        summary: str = "",
        version_number: Optional[int] = None,
    ) -> ChapterVersion:
        """添加新版本"""
        if version_number is None:
            version_number = max([v.version_number for v in self.versions], default=0) + 1
        
        version = ChapterVersion(
            version_id=str(uuid.uuid4())[:8],
            version_number=version_number,
            content=content,
            summary=summary,
            word_count=len(content),
        )
        self.versions.append(version)
        self.metadata.updated_at = datetime.now().isoformat()
        return version
    
    def get_version(self, version_number: int) -> Optional[ChapterVersion]:
        """获取指定版本"""
        for v in self.versions:
            if v.version_number == version_number:
                return v
        return None
    
    def get_content_at_version(self, version_number: int) -> Optional[str]:
        """获取指定版本正文"""
        v = self.get_version(version_number)
        return v.content if v else None
    
    def get_diff(self, v1: int, v2: int) -> "DiffResult":
        """对比两个版本的差异"""
        content1 = self.get_content_at_version(v1)
        content2 = self.get_content_at_version(v2)
        
        if content1 is None or content2 is None:
            raise ValueError(f"Version {v1} or {v2} not found")
        
        # 生成文本差异
        lines1 = content1.splitlines(keepends=True)
        lines2 = content2.splitlines(keepends=True)
        
        differ = difflib.unified_diff(
            lines1, lines2,
            fromfile=f"v{v1}",
            tofile=f"v{v2}",
            lineterm=""
        )
        
        diff_text = "".join(differ)
        
        # 统计改动行数
        added_lines = sum(1 for line in diff_text.splitlines() if line.startswith('+') and not line.startswith('+++'))
        removed_lines = sum(1 for line in diff_text.splitlines() if line.startswith('-') and not line.startswith('---'))
        
        return DiffResult(
            from_version=v1,
            to_version=v2,
            diff_text=diff_text,
            added_lines=added_lines,
            removed_lines=removed_lines,
            summary=self._generate_diff_summary(added_lines, removed_lines),
        )
    
    def _generate_diff_summary(self, added: int, removed: int) -> str:
        """生成差异摘要"""
        parts = []
        if added > 0:
            parts.append(f"+{added}行")
        if removed > 0:
            parts.append(f"-{removed}行")
        return ", ".join(parts) if parts else "无变动"
    
    def get_version_summary(self) -> list[dict]:
        """获取版本列表摘要"""
        return [
            {
                "version_id": v.version_id,
                "version_number": v.version_number,
                "created_at": v.created_at,
                "summary": v.summary,
                "word_count": v.word_count,
                "is_current": v == self.current_version,
            }
            for v in sorted(self.versions, key=lambda x: x.version_number)
        ]


@dataclass
class DiffResult:
    """差异对比结果"""
    from_version: int
    to_version: int
    diff_text: str
    added_lines: int
    removed_lines: int
    summary: str


class ChapterCollection:
    """章节集合 - 管理一本书的所有章节"""
    
    def __init__(self, book_path: Path):
        self.book_path = book_path
        self.chapters: dict[str, Chapter] = {}
        self._load_all()
    
    def _load_all(self):
        """加载所有章节"""
        chapters_dir = self.book_path / "chapters"
        if not chapters_dir.exists():
            return
        
        for yaml_file in chapters_dir.glob("chapter_*.yaml"):
            try:
                chapter = Chapter.from_yaml(yaml_file)
                self.chapters[chapter.metadata.chapter_id] = chapter
            except Exception as e:
                print(f"Warning: Failed to load {yaml_file}: {e}")
    
    def add(self, chapter: Chapter):
        """添加章节"""
        self.chapters[chapter.metadata.chapter_id] = chapter
    
    def get(self, chapter_id: str) -> Optional[Chapter]:
        """获取章节"""
        return self.chapters.get(chapter_id)
    
    def get_by_number(self, number: int) -> Optional[Chapter]:
        """通过章节号获取章节"""
        for ch in self.chapters.values():
            if ch.metadata.chapter_number == number:
                return ch
        return None
    
    def list_chapters(self) -> list[dict]:
        """列出所有章节（按序号排序）"""
        return [
            {
                "chapter_id": ch.metadata.chapter_id,
                "title": ch.metadata.title,
                "number": ch.metadata.chapter_number,
                "status": ch.metadata.status,
                "versions_count": len(ch.versions),
                "current_word_count": ch.current_version.word_count if ch.current_version else 0,
                "updated_at": ch.metadata.updated_at,
            }
            for ch in sorted(self.chapters.values(), key=lambda x: x.metadata.chapter_number)
        ]
    
    def save_all(self):
        """保存所有章节"""
        for chapter in self.chapters.values():
            chapter.save(self.book_path / "chapters")
    
    def update_sequence(self):
        """更新章节顺序（上章/下章关联）"""
        sorted_chapters = sorted(self.chapters.values(), key=lambda x: x.metadata.chapter_number)
        
        for i, chapter in enumerate(sorted_chapters):
            if i > 0:
                chapter.prev_chapter_id = sorted_chapters[i - 1].metadata.chapter_id
            else:
                chapter.prev_chapter_id = ""
            
            if i < len(sorted_chapters) - 1:
                chapter.next_chapter_id = sorted_chapters[i + 1].metadata.chapter_id
            else:
                chapter.next_chapter_id = ""
