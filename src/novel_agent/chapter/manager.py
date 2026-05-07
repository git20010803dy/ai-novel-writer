"""章节管理器"""

from dataclasses import dataclass
from pathlib import Path
from typing import Optional
import yaml


@dataclass
class Chapter:
    """章节"""
    id: str
    title: str
    overview: str
    status: str = "draft"  # draft/writing/completed
    word_count: int = 0
    content_path: Optional[Path] = None


class ChapterManager:
    """章节管理器"""
    
    def __init__(self, project_dir: Path):
        self.project_dir = project_dir
        self.chapters_dir = project_dir / "chapters"
        self.chapters_dir.mkdir(exist_ok=True)
        
        self._chapters: dict[str, Chapter] = {}
        self._load_chapters()
    
    def _load_chapters(self):
        """加载章节列表"""
        # 加载 chapters.yaml
        chapters_file = self.project_dir / "chapters.yaml"
        
        if chapters_file.exists():
            with open(chapters_file, "r", encoding="utf-8") as f:
                data = yaml.safe_load(f) or {}
            
            for ch in data.get("chapters", []):
                self._chapters[ch["id"]] = Chapter(
                    id=ch["id"],
                    title=ch["title"],
                    overview=ch.get("overview", ""),
                    status=ch.get("status", "draft"),
                    word_count=ch.get("word_count", 0),
                )
    
    def _save_chapters(self):
        """保存章节列表"""
        chapters_file = self.project_dir / "chapters.yaml"
        
        data = {
            "chapters": [
                {
                    "id": ch.id,
                    "title": ch.title,
                    "overview": ch.overview,
                    "status": ch.status,
                    "word_count": ch.word_count,
                }
                for ch in self._chapters.values()
            ]
        }
        
        with open(chapters_file, "w", encoding="utf-8") as f:
            yaml.dump(data, f, allow_unicode=True, default_flow_style=False)
    
    def create_chapter(self, title: str, overview: str = "") -> Chapter:
        """创建新章节"""
        chapter_id = f"ch_{len(self._chapters) + 1:03d}"
        
        chapter = Chapter(
            id=chapter_id,
            title=title,
            overview=overview,
            status="draft",
            content_path=self.chapters_dir / f"{chapter_id}.md",
        )
        
        self._chapters[chapter_id] = chapter
        self._save_chapters()
        
        return chapter
    
    def get_chapter(self, chapter_id: str) -> Optional[Chapter]:
        """获取章节"""
        return self._chapters.get(chapter_id)
    
    def list_chapters(self) -> list[Chapter]:
        """列出所有章节"""
        return sorted(self._chapters.values(), key=lambda c: c.id)
    
    def update_chapter(self, chapter_id: str, **kwargs):
        """更新章节"""
        if chapter_id in self._chapters:
            chapter = self._chapters[chapter_id]
            for key, value in kwargs.items():
                if hasattr(chapter, key):
                    setattr(chapter, key, value)
            self._save_chapters()
    
    def save_content(self, chapter_id: str, content: str):
        """保存章节内容"""
        chapter = self._chapters.get(chapter_id)
        if not chapter:
            return
        
        # 保存到文件
        content_file = self.chapters_dir / f"{chapter_id}.md"
        
        # 构建文件内容
        file_content = f"""# {chapter.title}

## 概述
{chapter.overview}

---

## 正文

{content}
"""
        
        content_file.write_text(file_content, encoding="utf-8")
        chapter.content_path = content_file
        chapter.status = "completed"
        chapter.word_count = len(content)
        
        self._save_chapters()
