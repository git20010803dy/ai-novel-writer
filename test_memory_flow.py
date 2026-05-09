"""
测试新的三层记忆系统流程：

1. 对话 → 写入 dialogue/{date}.yaml
2. compress → 写入 memory.md + memory_{date}.md
3. 检索 → 从 memory.md 关键词索引 → dialogue/{date}.yaml
"""
import sys
sys.path.insert(0, 'src')

from pathlib import Path
from novel_agent.book import Book
from novel_agent.models.factory import get_provider
from novel_agent.session.roleplay import RoleplayExtractor
from novel_agent.session.branch_manager import BranchManager
from novel_agent.session.models import SessionContext, SessionMode, RoleplayConfig
from datetime import datetime

book_path = Path("data/books/草原窄门_v12_final")
book = Book.load(book_path)
provider = get_provider('longcat')
branch_manager = BranchManager(book.path)

ctx = SessionContext(mode=SessionMode.ROLEPLAY)
ctx.selected_character = '萨阿黛'
ctx.roleplay_config = RoleplayConfig(max_history=5, keep_recent=2)
ctx.roleplay_message_count = 0

extractor = RoleplayExtractor(provider, book, branch_manager, selected_character='萨阿黛')

print("=" * 60)
print("测试 1: 对话 → 写入 dialogue.yaml")
print("=" * 60)

# 模拟几轮对话
today = datetime.now().strftime("%Y-%m-%d")

result1 = extractor.extract("你好", ctx, [])
print(f"萨阿黛: {result1.response[:100]}...")

result2 = extractor.extract("你有喜欢的人吗？", ctx, [
    {"role": "user", "content": "你好", "char_name": "用户"},
    {"role": "assistant", "content": result1.response, "char_name": "萨阿黛"},
])
print(f"萨阿黛: {result2.response[:100]}...")

# 检查 dialogue 文件
dialogue_file = extractor._get_dialogue_file(today)
print(f"\n对话日志文件: {dialogue_file}")
print(f"文件存在: {dialogue_file.exists()}")

if dialogue_file.exists():
    import yaml
    with open(dialogue_file, 'r', encoding='utf-8') as f:
        data = yaml.safe_load(f)
    print(f"条目数量: {len(data.get('条目', []))}")
    for entry in data.get('条目', []):
        print(f"  [{entry['索引']}] 用户: {entry['用户'][:30]}...")
        print(f"       关键词: {entry['关键词'][:5]}")

print()
print("=" * 60)
print("测试 2: compress → 写入 memory.md + memory_{date}.md")
print("=" * 60)

# 模拟 compress
session_history = [
    {"role": "user", "content": "你好", "char_name": "用户"},
    {"role": "assistant", "content": result1.response, "char_name": "萨阿黛"},
    {"role": "user", "content": "你有喜欢的人吗？", "char_name": "用户"},
    {"role": "assistant", "content": result2.response, "char_name": "萨阿黛"},
]

compress_result = extractor.compress_and_save('萨阿黛', session_history)
print(f"压缩结果: {compress_result}")

# 检查 memory 文件
memory_file = extractor._get_memory_file('萨阿黛')
print(f"\nmemory.md: {memory_file}")
print(f"文件存在: {memory_file.exists()}")
if memory_file.exists():
    print("\nmemory.md 内容:")
    print(memory_file.read_text(encoding='utf-8'))

daily_memory = Path(book.path) / "characters" / "萨阿黛" / f"memory_{today}.md"
print(f"\nmemory_{today}.md: {daily_memory}")
print(f"文件存在: {daily_memory.exists()}")
if daily_memory.exists():
    print("\nmemory_{date}.md 内容:")
    print(daily_memory.read_text(encoding='utf-8'))

print()
print("=" * 60)
print("测试 3: 检索流程")
print("=" * 60)

# 测试检索
retrieved = extractor._retrieve_relevant_memories("明远收下挂坠了吗？", [], '萨阿黛')
print(f"检索结果（关键词'挂坠'）:\n{retrieved[:300] if retrieved else '(无结果)'}")

print()
print("=" * 60)
print("ALL TESTS DONE")
print("=" * 60)
