"""
测试新三要素提取流程：
处理草原窄门.txt，验证：
1. 提示词输出新结构（soul/memory/relationships）
2. CharacterCard 正确合并字段
3. Book.save() 写入新三文件格式
"""
import sys
sys.path.insert(0, 'src')

from pathlib import Path
from novel_agent.book import Book
from novel_agent.models.factory import get_provider
from novel_agent.session import SessionManager, SessionMode

# 使用新三要素配置
enrich_config = {
    "extract_temperature": 0.3,
    "extract_max_tokens": 4000,
    "history_lines": 3,
    "roleplay_temperature": 0.8,
    "character_card_format": "new",  # 使用新格式
}

book_path = Path("data/books/草原窄门_test_enrich")
book_path.mkdir(parents=True, exist_ok=True)

# 创建或加载书籍
if (book_path / "book.yaml").exists():
    book = Book.load(book_path)
    print(f"已加载书籍: {book.title}")
else:
    book = Book.create(
        title="草原窄门",
        genre="小说",
        description="测试新三要素提取",
        path=book_path,
    )
    print(f"已创建书籍: {book.title}")

# 设置 provider
provider = get_provider("longcat")
provider.temperature = 0.5

# 创建会话管理器（传入 enrich_config）
manager = SessionManager(book, provider)

# 为 SessionManager 注入 enrich_config
# 这里通过 create_session 传入配置
# 我们直接用 EnrichmentExtractor 测试

from novel_agent.session.enricher import EnrichmentExtractor
from novel_agent.session.models import SessionContext

extractor = EnrichmentExtractor(provider, book, config=enrich_config)
ctx = SessionContext(mode=SessionMode.ENRICH)

# 读取小说文件
novel_file = Path("tests/草原窄门.txt")
text = novel_file.read_text(encoding="utf-8")

# 取前 3000 字测试
chunk = text[:3000]
print(f"\n输入文本长度: {len(chunk)}")
print(f"预览: {chunk[:200]}...")
print()

# 调用提取
print("调用 EnrichmentExtractor.extract()...")
result = extractor.extract(chunk, ctx, [])

print(f"\n返回 items 数量: {len(result.items)}")
for item in result.items:
    print(f"\n--- 角色: {item.name} ---")
    print(f"   action: {item.action.value}")
    print(f"   status: {item.status.value}")
    print(f"   data 字段:")
    for k, v in item.data.items():
        if v and str(v).strip():
            if isinstance(v, (dict, list)):
                print(f"     {k}: {str(v)[:100]}")
            else:
                print(f"     {k}: {str(v)[:100]}")

# 确认角色（模拟 confirm）
print("\n\n调用 extractor.confirm() 确认角色...")
for item in result.items:
    if item.type.value == "character":
        ok = extractor.confirm(item, ctx)
        print(f"  confirm({item.name}): {ok}")

# 保存书籍
book.save()
print(f"\n书籍已保存到: {book.path}")

# 检查输出目录
chars_dir = book.path / "characters"
print(f"\n角色目录: {chars_dir}")
if chars_dir.exists():
    for item in chars_dir.iterdir():
        if item.is_dir():
            print(f"\n  📁 {item.name}/")
            for f in item.iterdir():
                if f.is_dir():
                    print(f"      📁 {f.name}/")
                    for sf in f.iterdir():
                        print(f"        - {sf.name}")
                else:
                    print(f"        - {f.name}")
        else:
            print(f"  - {item.name}")
else:
    # 旧格式
    print(f"\n  (旧格式文件)")
    for f in chars_dir.glob("*.yaml"):
        print(f"  - {f.name}")

# 检查最终角色卡内容
print("\n\n最终 CharacterCard 字段:")
for name, char in book.characters.items():
    print(f"\n  {name}:")
    print(f"    role: {char.role}")
    print(f"    personality: {char.personality[:50] if char.personality else '(空)'}")
    print(f"    appearance: {char.appearance[:50] if char.appearance else '(空)'}")
    print(f"    speech_style: {char.speech_style[:50] if char.speech_style else '(空)'}")
    print(f"    habits: {char.habits[:50] if char.habits else '(空)'}")
    print(f"    mannerisms: {char.mannerisms[:50] if char.mannerisms else '(空)'}")
    print(f"    interests: {char.interests[:50] if char.interests else '(空)'}")
    print(f"    background: {char.background[:50] if char.background else '(空)'}")
    print(f"    age: {char.age}")
    print(f"    gender: {char.gender}")
    print(f"    state: {char.state.location}, {char.state.mood}")
    print(f"    relationships: {len(char.relationships)}")
    for r in char.relationships:
        print(f"      - {r.target}: {r.type} ({r.status})")

print("\n\n=== 测试完成 ===")
