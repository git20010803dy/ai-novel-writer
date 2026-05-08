#!/usr/bin/env python3
"""
角色对话系统测试 v2 - 更有剧情张力的对话
"""
import sys
sys.path.insert(0, 'src')

from pathlib import Path
from novel_agent.book import Book
from novel_agent.models.factory import get_provider
from novel_agent.session.models import Session, SessionContext, SessionMode, RoleplayConfig
from novel_agent.session.router import SessionOrchestrator


def main():
    print("=" * 60)
    print("角色对话系统测试 v2 - 有剧情张力")
    print("=" * 60)

    # 加载 Book
    book_path = Path("data/books/草原窄门_v12_final")
    book = Book.load(book_path)

    # 加载 Provider
    provider = get_provider("longcat")
    print(f"Provider: {provider.name} ({provider.default_model})")

    # 创建会话，max_history=3 方便测试压缩
    roleplay_config = RoleplayConfig(max_history=3, keep_recent=2)
    context = SessionContext(mode=SessionMode.ROLEPLAY, roleplay_config=roleplay_config)
    session = Session(
        book_id=book.id,
        mode=SessionMode.ROLEPLAY,
        model=provider.default_model or provider.name,
        temperature=0.8,
        title="测试会话",
        context=context,
    )
    orch = SessionOrchestrator(session=session, book=book, provider=provider)

    # 清空分支记忆
    branch_file = book_path / "dialogue_branches" / "萨阿黛_branch.md"
    if branch_file.exists():
        branch_file.unlink()

    # 设置选中角色
    orch.set_selected_character("萨阿黛")
    print(f"\n已选择角色: 萨阿黛")
    print(f"压缩配置: max_history={roleplay_config.max_history}, keep_recent={roleplay_config.keep_recent}")

    # ===== 测试：更有剧情张力的对话 =====
    dialogues = [
        # 第1轮 - 告白相关
        "我有件事想告诉你，其实我喜欢你很久了",
        # 第2轮 - 收到礼物
        "对了，这是我亲手做的护身符，送给你",
        # 第3轮 - 触发压缩，检验是否能记住"告白"和"收到礼物"
        "你愿意做我女朋友吗？",
    ]

    for i, user_input in enumerate(dialogues, 1):
        print(f"\n{'='*60}")
        print(f"第{i}轮")
        print(f"{'='*60}")
        print(f"用户: {user_input}")
        result = orch.process(user_input)
        print(f"\n萨阿黛回复:\n{result.response}")
        print(f"\n消息计数: {session.context.roleplay_message_count}")

    # 检查压缩后的分支记忆
    print(f"\n{'='*60}")
    print("压缩后的萨阿黛分支记忆")
    print(f"{'='*60}")
    if branch_file.exists():
        with open(branch_file, 'r', encoding='utf-8') as f:
            content = f.read()
            print(f"(共 {len(content)} 字符)")
            print(content)
    else:
        print("(无)")

    # ===== 测试2：明远角色 =====
    print(f"\n{'='*60}")
    print("测试2：明远角色")
    print(f"{'='*60}")

    mingyuan_branch = book_path / "dialogue_branches" / "明远_branch.md"
    if mingyuan_branch.exists():
        mingyuan_branch.unlink()

    orch.set_selected_character("明远")

    mingyuan_dialogues = [
        "我是新来的转学生，想请教你一些写诗的事",
        "听说你的诗写得很好，能教教我吗？",
        "你下一本诗集打算写什么主题？",
    ]

    for i, user_input in enumerate(mingyuan_dialogues, 1):
        print(f"\n--- 第{i}轮 ---")
        print(f"用户: {user_input}")
        result = orch.process(user_input)
        print(f"\n明远回复:\n{result.response[:500]}")

    print(f"\n{'='*60}")
    print("测试完成")
    print(f"{'='*60}")


if __name__ == "__main__":
    main()
