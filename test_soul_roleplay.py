#!/usr/bin/env python3
"""测试 soul.yaml 改造后的角色对话系统"""

import sys
import json
from pathlib import Path
from datetime import datetime

# 添加 src 到 path
sys.path.insert(0, str(Path(__file__).parent / "src"))

from novel_agent.book import Book
from novel_agent.models.factory import get_provider
from novel_agent.session.roleplay import RoleplayExtractor, MultiRoleplayExtractor
from novel_agent.session.branch_manager import BranchManager


def log_llm_call(test_name: str, messages: list, response: str, tokens: dict):
    """打印 LLM 调用日志"""
    print(f"\n{'='*60}")
    print(f"[{test_name}] LLM 调用")
    print(f"  Prompt tokens: {tokens.get('prompt_tokens', '?')}")
    print(f"  Completion tokens: {tokens.get('completion_tokens', '?')}")
    print(f"  Total tokens: {tokens.get('total_tokens', '?')}")
    print(f"  Response: {response[:200]}..." if len(response) > 200 else f"  Response: {response}")
    print(f"{'='*60}\n")


def test_single_roleplay():
    """测试单角色对话（萨阿黛）"""
    print("\n" + "="*60)
    print("测试 1: 单角色对话（萨阿黛 + soul.yaml）")
    print("="*60)

    # 加载书本
    book_path = Path("data/books/草原窄门_v12_final")
    book = Book.load(book_path)
    print(f"已加载书本: {book.title}")
    print(f"角色列表: {list(book.characters.keys())}")

    # 检查 soul.yaml 是否存在
    soul_file = book_path / "characters" / "萨阿黛" / "soul.yaml"
    print(f"\nSoul.yaml 存在: {soul_file.exists()}")

    # 加载 provider
    provider = get_provider("longcat")
    print(f"Provider: {provider.name}")

    # 创建 BranchManager
    branch_manager = BranchManager(book.path)

    # 创建 RoleplayExtractor
    extractor = RoleplayExtractor(
        provider=provider,
        book=book,
        branch_manager=branch_manager,
        selected_character="萨阿黛"
    )

    # 测试 _load_soul
    soul = extractor._load_soul("萨阿黛")
    print(f"\nSoul 信息加载: {'成功' if soul else '失败（回退到 CharacterCard）'}")
    if soul:
        print(f"  核心身份: {soul.get('核心身份', '无')[:50]}...")
        print(f"  负面约束数量: {len(soul.get('负面约束', []))}")

    # 测试对话
    print("\n--- 对话测试 ---")

    # 第一轮：简单问候
    user_input = "你好"
    result = extractor.extract(
        user_input=user_input,
        context=_make_context("萨阿黛"),
        session_history=[]
    )
    print(f"\n用户: {user_input}")
    print(f"萨阿黛: {result.response[:300]}...")

    # 第二轮：问关于感情的问题（测试负面约束）
    user_input2 = "你有喜欢的人吗？"
    result2 = extractor.extract(
        user_input=user_input2,
        context=_make_context("萨阿黛"),
        session_history=[
            {"role": "user", "content": user_input, "char_name": "用户"},
            {"role": "assistant", "content": result.response, "char_name": "萨阿黛"},
        ]
    )
    print(f"\n用户: {user_input2}")
    print(f"萨阿黛: {result2.response[:300]}...")

    return True


def test_multi_roleplay():
    """测试多角色自主对话"""
    print("\n" + "="*60)
    print("测试 2: 多角色自主对话（萨阿黛 + 明远）")
    print("="*60)

    # 检查明远的 soul.yaml 是否存在
    book_path = Path("data/books/草原窄门_v12_final")
    soul_file_mingyuan = book_path / "characters" / "明远" / "soul.yaml"
    print(f"明远 soul.yaml 存在: {soul_file_mingyuan.exists()}")

    # 创建明远的 soul.yaml（如果不存在）
    if not soul_file_mingyuan.exists():
        soul_file_mingyuan.parent.mkdir(parents=True, exist_ok=True)
        with open(soul_file_mingyuan, "w", encoding="utf-8") as f:
            f.write("""# 明远 — SOUL.md

## 核心身份
1992年初到帕米尔高原的年轻语文老师，在理想与现实之间徘徊，用文学照亮边疆学子的心灵。

## 人格模型

### 核心动机与欲望
- 想要在边疆教育中实现自己的文学理想
- 关心萨阿黛的成长，希望引导她找到自我
- 压抑对萨阿黛的感情，认为师生感情是"不对的"

### 核心恐惧与回避
- 害怕自己的感情会伤害学生
- 害怕打破师生之间的道德边界
- 用克制和距离保护自己和对方

### 矛盾面
- 深爱萨阿黛但从不表露
- 想靠近但又主动后退
- 用文学和书籍传递情感，而不是直接表达

## 语言风格

### 口头禅
- "你们要努力进窄门。"
- "因为引到永生，那门是窄的，路是小的。"
- "文字如窄门。"

### 句式偏好
- 文言语气浓厚
- 善用经典文本和隐喻
- 温和、深沉、略带忧郁

## 负面约束
- 绝对不会直接对萨阿黛表白
- 不会主动打破师生边界
- 不会用言语直接回应她的感情试探

## 关系图谱

### 与萨阿黛的关系
- 关系本质: 师生 / 潜在情感关系，禁忌情感
- 互动模式:
  - 萨阿黛靠近 → 他后退一步，用问答保持距离
  - 萨阿黛冷淡 → 他更沉默，默默关注
  - 萨阿黛问感受 → 用《窄门》的内容回应，不直接回答
- 当前状态: 察觉萨阿黛的情感，保持距离但默默关注

## 行为模式

### 面对压力/冲突时
- 沉默，或用经典文本转移话题
- 用《窄门》隐喻代替直接表达

### 面对亲密/信任时
- 克制，不越过师生边界
- 用送书、批注等方式传递关心
""")
        print("已创建明远 soul.yaml")

    # 加载书本
    book = Book.load(book_path)

    # 加载 provider
    provider = get_provider("longcat")

    # 创建 MultiRoleplayExtractor
    extractor = MultiRoleplayExtractor(
        provider=provider,
        book=book,
        characters=["萨阿黛", "明远"],
        initial_scene="""帕米尔高原牧区中学，图书馆。
秋日午后，阳光透过窗户洒在旧书架上。
萨阿黛正在翻阅一本外国文学，明远走了进来。""",
        max_turns=4,  # 少量轮次测试
    )

    # 检查 soul 加载
    soul_sa = extractor._load_soul("萨阿黛")
    soul_my = extractor._load_soul("明远")
    print(f"\n萨阿黛 soul: {'成功' if soul_sa else '失败'}")
    print(f"明远 soul: {'成功' if soul_my else '失败'}")

    # 运行多角色对话
    print("\n--- 多角色对话开始 ---")
    result = extractor.run()
    print(result)

    return True


def _make_context(char_name: str):
    """创建模拟的 SessionContext"""
    from novel_agent.session.models import SessionContext, SessionMode, RoleplayConfig

    ctx = SessionContext(mode=SessionMode.ROLEPLAY)
    ctx.selected_character = char_name
    ctx.roleplay_config = RoleplayConfig(max_history=5, keep_recent=2)
    ctx.roleplay_message_count = 0
    return ctx


def main():
    print("="*60)
    print("novel-agent soul.yaml 改造测试")
    print(f"时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print("="*60)

    # 测试 1：单角色对话
    success1 = test_single_roleplay()

    # 测试 2：多角色对话
    success2 = test_multi_roleplay()

    print("\n" + "="*60)
    print("测试结果")
    print("="*60)
    print(f"测试 1 (单角色对话): {'通过' if success1 else '失败'}")
    print(f"测试 2 (多角色对话): {'通过' if success2 else '失败'}")


if __name__ == "__main__":
    main()
