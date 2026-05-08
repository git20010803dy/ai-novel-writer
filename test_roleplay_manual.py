#!/usr/bin/env python3
"""
手动测试角色对话系统
- 测试多轮对话
- 测试压缩触发
- 测试记忆累积
- 测试多角色
"""
import sys
sys.path.insert(0, 'src')

from pathlib import Path
from novel_agent.book import Book
from novel_agent.models.factory import get_provider
from novel_agent.session.models import Session, SessionContext, SessionMode, RoleplayConfig
from novel_agent.session.branch_manager import BranchManager
from novel_agent.session.router import SessionOrchestrator


def create_test_session(book: Book, provider, mode: SessionMode = SessionMode.ROLEPLAY) -> Session:
    """创建测试会话"""
    roleplay_config = RoleplayConfig(max_history=3, keep_recent=2)  # 测试用：3轮触发
    context = SessionContext(mode=mode, roleplay_config=roleplay_config)
    session = Session(
        book_id=book.id,
        mode=mode,
        model=getattr(provider, 'default_model', None) or provider.name,
        temperature=0.8,
        title="测试会话",
        context=context,
    )
    return session


def main():
    print("=" * 60)
    print("角色对话系统测试")
    print("=" * 60)

    # 加载 Book
    book_path = Path("data/books/草原窄门_v12_final")
    book = Book.load(book_path)
    print(f"\n已加载书籍: {book.title}")
    print(f"角色列表: {list(book.characters.keys())}")

    # 加载 Provider
    provider = get_provider("minimax")
    print(f"Provider: {provider.name} ({provider.default_model})")

    # 清空测试角色的分支记忆
    branch_file = book_path / "dialogue_branches" / "萨阿黛_branch.md"
    if branch_file.exists():
        branch_file.unlink()
        print(f"\n已清空分支记忆: {branch_file}")

    # 创建会话
    session = create_test_session(book, provider)
    orch = SessionOrchestrator(
        session=session,
        book=book,
        provider=provider,
    )

    # 设置选中角色
    orch.set_selected_character("萨阿黛")
    print(f"已选择角色: 萨阿黛")
    print(f"压缩配置: max_history={session.context.roleplay_config.max_history}, keep_recent={session.context.roleplay_config.keep_recent}")

    # ===== 测试1：多轮对话 =====
    print("\n" + "=" * 60)
    print("测试1：多轮对话")
    print("=" * 60)

    dialogues = [
        "你好",
        "你今天心情怎么样？",
        "我给你带了礼物",
    ]

    for i, user_input in enumerate(dialogues, 1):
        print(f"\n--- 第{i}轮 ---")
        print(f"用户: {user_input}")
        result = orch.process(user_input)
        print(f"萨阿黛: {result.response[:200]}...")
        print(f"消息计数: {session.context.roleplay_message_count}")

    # 检查压缩后的分支记忆
    print("\n" + "=" * 60)
    print("压缩后的分支记忆")
    print("=" * 60)
    if branch_file.exists():
        with open(branch_file, 'r', encoding='utf-8') as f:
            print(f.read())
    else:
        print("(无)")

    # ===== 测试2：多角色对话 =====
    print("\n" + "=" * 60)
    print("测试2：多角色对话 - 明远")
    print("=" * 60)

    # 清空明远的分支记忆
    mingyuan_branch = book_path / "dialogue_branches" / "明远_branch.md"
    if mingyuan_branch.exists():
        mingyuan_branch.unlink()

    # 切换到明远
    orch.set_selected_character("明远")
    print(f"已切换角色: 明远")

    mingyuan_dialogues = [
        "你最近在写什么诗？",
        "我想看看你写的诗",
        "这首诗是写给谁的？",
    ]

    for i, user_input in enumerate(mingyuan_dialogues, 1):
        print(f"\n--- 第{i}轮 ---")
        print(f"用户: {user_input}")
        result = orch.process(user_input)
        print(f"明远: {result.response[:200]}...")

    # 检查明远的分支记忆
    print("\n" + "=" * 60)
    print("明远的分支记忆")
    print("=" * 60)
    if mingyuan_branch.exists():
        with open(mingyuan_branch, 'r', encoding='utf-8') as f:
            print(f.read())
    else:
        print("(无)")

    # ===== 测试3：自主涌现剧情 =====
    print("\n" + "=" * 60)
    print("测试3：多角色互动 - 热依娜")
    print("=" * 60)

    # 清空热依娜的分支记忆
    reyina_branch = book_path / "dialogue_branches" / "热依娜_branch.md"
    if reyina_branch.exists():
        reyina_branch.unlink()

    # 切换到热依娜
    orch.set_selected_character("热依娜")
    print(f"已切换角色: 热依娜")

    reyina_dialogues = [
        "你好",
        "你认识萨阿黛吗？",
        "她和明远是什么关系？",
    ]

    for i, user_input in enumerate(reyina_dialogues, 1):
        print(f"\n--- 第{i}轮 ---")
        print(f"用户: {user_input}")
        result = orch.process(user_input)
        print(f"热依娜: {result.response[:200]}...")

    # 检查热依娜的分支记忆
    print("\n" + "=" * 60)
    print("热依娜的分支记忆")
    print("=" * 60)
    if reyina_branch.exists():
        with open(reyina_branch, 'r', encoding='utf-8') as f:
            print(f.read())
    else:
        print("(无)")

    print("\n" + "=" * 60)
    print("测试完成")
    print("=" * 60)


if __name__ == "__main__":
    main()
