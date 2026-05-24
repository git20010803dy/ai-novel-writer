"""
完整处理草原窄门.txt：
- 分块提取（每块3000字）
- 自动确认所有角色/事件/地点
- 使用新三要素配置
- 输出完整统计
"""
import sys
sys.path.insert(0, 'src')

from pathlib import Path
import time
from novel_agent.book import Book
from novel_agent.models.factory import get_provider
from novel_agent.session.enricher import EnrichmentExtractor
from novel_agent.session.models import SessionContext, SessionMode

# 使用新三要素配置
enrich_config = {
    "extract_temperature": 0.3,
    "extract_max_tokens": 4000,
    "history_lines": 3,
    "roleplay_temperature": 0.8,
    "character_card_format": "new",
}

book_path = Path("data/books/草原窄门_test_full")
book_path.mkdir(parents=True, exist_ok=True)

# 创建或加载书籍
if (book_path / "book.yaml").exists():
    book = Book.load(book_path)
    print(f"已加载书籍: {book.title}")
else:
    book = Book.create(
        title="草原窄门",
        genre="小说",
        description="从文本提取生成",
        path=book_path,
    )
    print(f"已创建书籍: {book.title}")

provider = get_provider("longcat")
provider.temperature = 0.5

# 直接用 EnrichmentExtractor 逐块处理
extractor = EnrichmentExtractor(provider, book, config=enrich_config)
ctx = SessionContext(mode=SessionMode.ENRICH)

# 初始化世界
if book.world is None:
    book.init_world()

# 读取小说
novel_file = Path("tests/草原窄门.txt")
text = novel_file.read_text(encoding="utf-8")
total_chars = len(text)
print(f"小说总字数: {total_chars:,}")

# 分块
def chunk_text(text: str, chunk_size: int = 3000, overlap: int = 200) -> list[str]:
    chunks = []
    paragraphs = text.split('\n')
    current_chunk = []
    current_size = 0
    for para in paragraphs:
        para_size = len(para)
        if para_size > chunk_size:
            if current_chunk:
                chunks.append('\n'.join(current_chunk))
                current_chunk = []
                current_size = 0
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
        elif current_size + para_size + 1 > chunk_size:
            chunks.append('\n'.join(current_chunk))
            current_chunk = [para]
            current_size = para_size
        else:
            current_chunk.append(para)
            current_size += para_size + 1
    if current_chunk:
        chunks.append('\n'.join(current_chunk))
    return chunks

chunks = chunk_text(text, chunk_size=3000)
print(f"分块数: {len(chunks)}")
print("-" * 60)

stats = {
    "total_chunks": len(chunks),
    "processed_chunks": 0,
    "characters_created": set(),
    "locations_created": set(),
    "events_created": set(),
    "llm_calls": 0,
}

start_time = time.time()

for i, chunk in enumerate(chunks, 1):
    print(f"\n[{i}/{len(chunks)}] 处理中... ({len(chunk):,}字符)")

    # 调用提取
    result = extractor.extract(chunk, ctx, [])
    stats["llm_calls"] += 1

    # 统计提取项
    chars = [item for item in result.items if item.type.value == "character"]
    locs = [item for item in result.items if item.type.value in ("location", "world_setting")]
    evts = [item for item in result.items if item.type.value == "event"]

    print(f"  提取: {len(chars)}角色 {len(locs)}地点 {len(evts)}事件")

    # 确认所有项
    for item in result.items:
        ok = extractor.confirm(item, ctx)
        if ok:
            if item.type.value == "character":
                stats["characters_created"].add(item.name)
            elif item.type.value in ("location", "world_setting"):
                stats["locations_created"].add(item.name)
            elif item.type.value == "event":
                stats["events_created"].add(item.name)

    # 保存
    book.save()
    stats["processed_chunks"] = i

    # 预览响应前2行
    if result.response:
        lines = [l for l in result.response.split('\n') if l.strip()]
        for line in lines[:2]:
            print(f"  {line}")

elapsed = time.time() - start_time

print("\n" + "=" * 60)
print("处理完成!")
print(f"总字符数: {total_chars:,}")
print(f"分块数: {stats['total_chunks']}")
print(f"LLM调用次数: {stats['llm_calls']}")
print(f"耗时: {elapsed:.1f}秒")
print(f"创建角色: {len(stats['characters_created'])} - {sorted(stats['characters_created'])}")
print(f"创建地点: {len(stats['locations_created'])}")
print(f"创建事件: {len(stats['events_created'])}")
print(f"当前书籍角色: {book.list_characters()}")
print("=" * 60)

# 保存
book.save()
print(f"\n书籍已保存: {book.path}")

# 检查输出
chars_dir = book.path / "characters"
print(f"\n角色目录结构:")
if chars_dir.exists():
    for item in sorted(chars_dir.iterdir()):
        if item.is_dir():
            files = list(item.iterdir())
            print(f"  📁 {item.name}/  ({len(files)}项)")
        else:
            print(f"  - {item.name}")

# 打印几个关键角色的最终数据
print("\n\n=== 关键角色数据预览 ===")
for name in ["萨阿黛", "明远"]:
    if name in book.characters:
        char = book.characters[name]
        print(f"\n{name}:")
        print(f"  role: {char.role}")
        print(f"  personality: {char.personality[:80] if char.personality else '(空)'}")
        print(f"  appearance: {char.appearance[:80] if char.appearance else '(空)'}")
        print(f"  speech_style: {char.speech_style[:80] if char.speech_style else '(空)'}")
        print(f"  habits: {char.habits[:80] if char.habits else '(空)'}")
        print(f"  mannerisms: {char.mannerisms[:80] if char.mannerisms else '(空)'}")
        print(f"  interests: {char.interests[:80] if char.interests else '(空)'}")
        print(f"  background: {char.background[:80] if char.background else '(空)'}")
        print(f"  core_traits: {len(char.core_traits)}条")
        for t in char.core_traits[:3]:
            print(f"    - {t.trait}: {t.example[:50] if t.example else ''}")
        print(f"  relationships: {len(char.relationships)}条")
        for r in char.relationships[:3]:
            print(f"    - {r.target}: {r.type}")
        print(f"  state: {char.state.location} / {char.state.mood}")
        print(f"  recent_events: {len(char.state.recent_events)}条")
        for ev in char.state.recent_events[:3]:
            print(f"    - {ev[:60]}")

# 检查 world 数据
if book.world:
    print(f"\n\n世界数据:")
    print(f"  地点数: {len(book.world.locations) if book.world.locations else 0}")
    print(f"  事件数: {len(book.world.events) if book.world.events else 0}")
    if book.world.locations:
        for loc in list(book.world.locations)[:3]:
            print(f"    - {loc.name}: {loc.description[:60] if loc.description else '(空)'}")

print("\n\n=== 完成 ===")
