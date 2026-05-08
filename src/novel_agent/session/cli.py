"""会话CLI工具 - 用于测试会话功能"""

import sys
sys.path.insert(0, 'src')

from pathlib import Path
from typing import Optional
import textwrap

from novel_agent.book import Book
from novel_agent.models.factory import get_provider, list_providers
from novel_agent.session import SessionManager, SessionMode, SessionOrchestrator, EnrichmentExtractor
from novel_agent.session.models import Session
from novel_agent.memory.character import CharacterCard
from novel_agent.logs.logger import get_logger


class SessionCLI:
    """会话命令行工具"""

    def __init__(self, book_path: Path):
        self.book_path = book_path
        self.book: Optional[Book] = None
        self.manager: Optional[SessionManager] = None
        self.orchestrator: Optional[SessionOrchestrator] = None
        self.provider = None

    def init(self, provider_name: str = "longcat", model: str = None, temperature: float = 0.7):
        """初始化"""
        # 加载或创建书
        if self.book_path.exists() and (self.book_path / "book.yaml").exists():
            self.book = Book.load(self.book_path)
            print(f"已加载书籍: {self.book.title}")
        else:
            name = self.book_path.name
            self.book = Book.create(
                title=name,
                genre="小说",
                description="从文本提取生成",
                path=self.book_path,
            )
            print(f"已创建书籍: {self.book.title}")

        # 设置provider
        self.provider = get_provider(provider_name)
        if model:
            self.provider.model_name = model
        self.provider.temperature = temperature
        print(f"使用模型: {self.provider.name}, temperature: {temperature}")

        # 创建会话管理器
        self.manager = SessionManager(self.book, self.provider)

        return self

    def create_session(self, mode: SessionMode = SessionMode.ENRICH, title: str = ""):
        """创建新会话"""
        if not self.manager:
            raise RuntimeError("请先调用init()")

        session = self.manager.create_session(
            mode=mode,
            model=self.provider.name,
            temperature=self.provider.temperature,
            title=title or f"提取会话",
        )

        self.orchestrator = self.manager.get_orchestrator(session.id)
        print(f"\n创建会话: {session.id}")
        print(f"模式: {mode.value}")
        print(f"-" * 50)

        return session

    def process_input(self, user_input: str, auto_confirm: bool = False) -> dict:
        """处理用户输入

        Args:
            user_input: 用户输入文本
            auto_confirm: 是否自动确认所有提取项（auto_confirm模式下直接保存，不走context）
        """
        if not self.orchestrator:
            raise RuntimeError("请先创建会话")

        # 直接调用 extractor，把所有 items 放到结果里
        history = self.orchestrator.session.get_history()
        result = self.orchestrator.extractor.extract(
            user_input, self.orchestrator.session.context, history
        )

        # 添加用户消息
        self.orchestrator.session.add_message(
            role="user", content=user_input
        )

        # 添加助手消息
        self.orchestrator.session.add_message(
            role="assistant",
            content=result.response,
            extracted_items=[i.to_dict() for i in result.items],
        )

        # 添加到 context
        for item in result.items:
            if item.status.value == "pending":
                self.orchestrator.session.context.add_pending(item)

        # 更新上下文
        if result.context_update:
            for key, value in result.context_update.items():
                if hasattr(self.orchestrator.session.context, key):
                    attr = getattr(self.orchestrator.session.context, key)
                    if isinstance(attr, list) and isinstance(value, list):
                        attr.extend(value)
                    else:
                        setattr(self.orchestrator.session.context, key, value)

        # auto_confirm: 直接确认所有项（不走context）
        saved_items = []
        if auto_confirm and result.items:
            # 确保world已初始化（event/location类型需要）
            if self.book.world is None:
                self.book.init_world()
            for item in result.items:
                if self.orchestrator.extractor.confirm(item, self.orchestrator.session.context):
                    saved_items.append(item.to_dict())
            # 保存书籍数据（characters + world）
            self.book.save()

        self.orchestrator.session.save(Path(self.book.path))

        return {
            "response": result.response,
            "pending_items": [i for i in result.items if i.status.value == "pending"],
            "all_items": result.items,
            "saved_items": saved_items,
            "is_complete": False,
        }

    def confirm_all(self) -> dict:
        """确认所有待确认项"""
        if not self.orchestrator:
            raise RuntimeError("请先创建会话")

        result = self.orchestrator.confirm_all()

        return {
            "response": result.response,
            "saved_items": result.saved_items,
        }

    def get_book_characters(self) -> list:
        """获取书的角色列表"""
        if not self.book:
            return []
        return self.book.list_characters()

    def get_session_status(self) -> dict:
        """获取会话状态"""
        if not self.orchestrator:
            return {}
        return self.orchestrator.get_status()


def chunk_text(text: str, chunk_size: int = 3000, overlap: int = 200) -> list[str]:
    """
    将长文本分块，支持重叠以保持上下文连续性

    Args:
        text: 原始文本
        chunk_size: 每块最大字符数
        overlap: 相邻块之间的重叠字符数

    Returns:
        文本块列表
    """
    chunks = []

    # 按段落分割
    paragraphs = text.split('\n')

    current_chunk = []
    current_size = 0

    for para in paragraphs:
        para_size = len(para)

        # 如果当前段落就超过chunk_size，按句子分割
        if para_size > chunk_size:
            # 先保存当前块
            if current_chunk:
                chunks.append('\n'.join(current_chunk))
                current_chunk = []
                current_size = 0

            # 按句子分割大段落
            sentences = para.split('。')
            for sent in sentences:
                sent = sent.strip()
                if not sent:
                    continue
                sent = sent + '。'

                if current_size + len(sent) > chunk_size:
                    if current_chunk:
                        chunks.append('\n'.join(current_chunk))
                    current_chunk = [sent]
                    current_size = len(sent)
                else:
                    current_chunk.append(sent)
                    current_size += len(sent)

        # 正常段落
        elif current_size + para_size + 1 > chunk_size:
            chunks.append('\n'.join(current_chunk))
            current_chunk = [para]
            current_size = para_size
        else:
            current_chunk.append(para)
            current_size += para_size + 1  # +1 for newline

    # 最后一个块
    if current_chunk:
        chunks.append('\n'.join(current_chunk))

    return chunks


def process_novel_file(
    book_path: Path,
    novel_file: Path,
    provider_name: str = "longcat",
    model: str = None,
    temperature: float = 0.5,
    chunk_size: int = 3000,
    auto_confirm: bool = False,
) -> dict:
    """
    处理小说文件，提取设定信息

    Args:
        book_path: 书籍保存路径
        novel_file: 小说文件路径
        provider_name: 使用的provider
        model: 模型名称
        temperature: 温度参数
        chunk_size: 每块最大字符数
        auto_confirm: 是否自动确认（测试用）

    Returns:
        处理结果统计
    """
    cli = SessionCLI(book_path)
    cli.init(provider_name=provider_name, model=model, temperature=temperature)

    # 创建会话
    cli.create_session(
        mode=SessionMode.ENRICH,
        title=f"提取: {novel_file.name}",
    )

    # 读取小说
    print(f"\n读取小说文件: {novel_file}")
    novel_text = novel_file.read_text(encoding="utf-8")
    total_chars = len(novel_text)
    print(f"总字符数: {total_chars:,}")

    # 分块
    chunks = chunk_text(novel_text, chunk_size=chunk_size)
    print(f"分块数: {len(chunks)}")
    print("-" * 50)

    # 统计
    stats = {
        "total_chunks": len(chunks),
        "processed_chunks": 0,
        "total_extracted": 0,
        "total_confirmed": 0,
        "characters_created": [],
        "chunks_results": [],
    }

    # 分块处理
    for i, chunk in enumerate(chunks, 1):
        print(f"\n[{i}/{len(chunks)}] 处理中... ({len(chunk):,}字符)")

        # 截取前200字预览
        preview = chunk[:200].replace('\n', ' ')
        print(f"  预览: {preview}...")

        # 处理输入
        result = cli.process_input(chunk, auto_confirm=auto_confirm)

        # 统计提取
        pending_count = len(result["pending_items"])
        stats["processed_chunks"] = i
        stats["total_extracted"] += pending_count

        print(f"  提取项: {pending_count}")

        # 显示响应摘要
        if result["response"]:
            lines = result["response"].split('\n')
            for line in lines[:5]:
                if line.strip():
                    print(f"  {line}")
            if len(lines) > 5:
                print(f"  ... (共{len(lines)}行)")

        # 自动确认（已由 process_input(auto_confirm=True) 处理）
        # 从 result 中拿 saved_items 统计
        if auto_confirm:
            stats["total_confirmed"] += len(result.get("saved_items", []))
            for item in result.get("saved_items", []):
                if item.get("type") == "character":
                    stats["characters_created"].append(item.get("name"))

        print(f"  当前角色数: {len(cli.get_book_characters())}")

    # 最终统计
    print("\n" + "=" * 50)
    print("处理完成!")
    print(f"总字符数: {stats['total_chunks']} chunks")
    print(f"提取项总数: {stats['total_extracted']}")
    print(f"确认项总数: {stats['total_confirmed']}")
    print(f"创建角色: {stats['characters_created']}")
    print(f"当前书籍角色: {cli.get_book_characters()}")
    print("=" * 50)

    # 保存书籍
    cli.book.save()
    print(f"\n书籍已保存: {book_path}")

    # 日志统计
    logger = get_logger()
    log_stats = logger.stats()
    print(f"\nLLM调用统计:")
    print(f"  总调用次数: {log_stats.get('total_calls', 0)}")
    print(f"  总Token消耗: {log_stats.get('total_tokens', 0):,}")

    return stats


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="处理小说文件，提取设定")
    parser.add_argument("novel_file", help="小说文件路径")
    parser.add_argument("--book-path", "-b", help="书籍保存路径，默认在data/books/下")
    parser.add_argument("--provider", "-p", default="longcat", help="使用的provider")
    parser.add_argument("--model", "-m", help="模型名称")
    parser.add_argument("--temperature", "-t", type=float, default=0.5, help="温度参数")
    parser.add_argument("--chunk-size", "-c", type=int, default=3000, help="每块最大字符数")
    parser.add_argument("--auto-confirm", action="store_true", help="自动确认所有提取项")

    args = parser.parse_args()

    novel_file = Path(args.novel_file)
    if not novel_file.exists():
        print(f"文件不存在: {novel_file}")
        sys.exit(1)

    # 默认book路径
    if not args.book_path:
        book_path = Path("data/books") / novel_file.stem
    else:
        book_path = Path(args.book_path)

    print(f"书籍将保存到: {book_path}")

    process_novel_file(
        book_path=book_path,
        novel_file=novel_file,
        provider_name=args.provider,
        model=args.model,
        temperature=args.temperature,
        chunk_size=args.chunk_size,
        auto_confirm=args.auto_confirm,
    )
