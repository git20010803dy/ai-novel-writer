"""
测试滑动窗口摘要 + 记忆更新完整流程。
"""
import sys, time
sys.path.insert(0, 'src')

from pathlib import Path
import yaml
from novel_agent.book import Book
from novel_agent.models.factory import get_provider
from novel_agent.session.roleplay import RoleplayExtractor
from novel_agent.session.branch_manager import BranchManager
from novel_agent.session.models import SessionContext, SessionMode

book_path = Path("data/books/草原窄门_v12_final")
book = Book.load(book_path)
provider = get_provider('longcat')
branch_manager = BranchManager(book.path)

# max_window=3（方便快速触发）
extractor = RoleplayExtractor(provider, book, branch_manager, selected_character='萨阿黛', max_window=3)
ctx = SessionContext(mode=SessionMode.ROLEPLAY)
ctx.selected_character = '萨阿黛'

session_history = []

questions = [
    "你好呀",
    "你在看什么书",
    "这本书讲什么",
    "能借我吗",
]

for q in questions:
    print(f"\n>>> 用户: {q}")
    time.sleep(8)  # 足够长避免限流
    r = extractor.extract(q, ctx, session_history)
    if r.context_update.get("session_history"):
        session_history = r.context_update["session_history"]
    print(f"萨阿黛: {r.response[:60]}...")
    print(f"history 长度: {len(session_history)}")

print()
print("=" * 60)
print("最终检查")
print("=" * 60)

mem = extractor._read_memory('萨阿黛')
print(f"memory.md 关键事件: {len(mem.get('关键事件', []))} 条")
for evt in mem.get('关键事件', []):
    print(f"  - {evt.get('事件')}")
print(f"关键词索引: {list(mem.get('关键词索引', {}).keys())[:10]}")

dia_file = Path("data/books/草原窄门_v12_final/dialogue/2026-05-08.yaml")
if dia_file.exists():
    with open(dia_file, 'r', encoding='utf-8') as f:
        dia = yaml.safe_load(f) or {}
    print(f"dialogue.yaml 条目: {len(dia.get('条目', []))} 条")
