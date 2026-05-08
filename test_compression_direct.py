#!/usr/bin/env python3
"""
直接测试 compress_and_save，打印 LLM 原始输出
"""
import sys
sys.path.insert(0, 'src')

from pathlib import Path
from novel_agent.book import Book
from novel_agent.models.factory import get_provider
from novel_agent.session.models import Session, SessionContext, SessionMode, RoleplayConfig
from novel_agent.session.router import SessionOrchestrator


def main():
    book_path = Path("data/books/草原窄门_v12_final")
    book = Book.load(book_path)
    provider = get_provider("longcat")

    roleplay_config = RoleplayConfig(max_history=999, keep_recent=999)  # 不触发压缩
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
    orch.set_selected_character("萨阿黛")

    # 清空分支记忆
    branch_file = book_path / "dialogue_branches" / "萨阿黛_branch.md"
    if branch_file.exists():
        branch_file.unlink()

    # 3轮有张力的对话
    dialogues = [
        "我有件事想告诉你，其实我喜欢你很久了",
        "对了，这是我亲手做的护身符，送给你，希望你能收下",
        "你愿意做我女朋友吗？",
    ]

    for i, user_input in enumerate(dialogues, 1):
        print(f"\n--- 第{i}轮 ---")
        result = orch.process(user_input)
        resp_preview = result.response[:100].replace('\n', ' ')
        print(f"用户: {user_input}")
        print(f"萨阿黛: {resp_preview}...")

    # 此时应该有6条消息
    history = session.get_history()
    print(f"\n=== 当前历史: {len(history)} 条 ===")
    for j, msg in enumerate(history, 1):
        role = msg.get('role', '')
        content = msg.get('content', '')[:60].replace('\n', ' ')
        print(f"  {j}. [{role}] {content}...")

    # 手动触发压缩，看原始输出
    print(f"\n=== 手动触发压缩 ===")
    result = orch.extractor.compress_and_save("萨阿黛", history)
    print(f"压缩结果: {result}")

    # 检查分支记忆
    print(f"\n=== 分支记忆 ===")
    if branch_file.exists():
        with open(branch_file, 'r', encoding='utf-8') as f:
            print(f.read())
    else:
        print("(无)")

    # 测试2：强制使用更宽松的提示词
    print(f"\n=== 测试2：宽松提示词 ===")
    if branch_file.exists():
        branch_file.unlink()

    from novel_agent.models.provider import ChatMessage

    # 直接用更宽松的提示词测试
    history_lines = []
    for msg in history:
        role = msg.get("role", "")
        content = msg.get("content", "")
        if role == "user":
            history_lines.append(f"【用户】：{content}")
        else:
            history_lines.append(f"【萨阿黛】：{content}")

    history_text = "\n".join(history_lines)

    loose_prompt = f"""从以下对话中提取所有值得角色长期记住的重要事件：

对话历史：
{history_text}

提取规则：
1. 只从【用户】消息中提取事件
2. 以下都是重要事件：告白、表白、送礼物、承诺、拒绝、关系变化
3. 用以下格式输出每条记忆：

- [角色, 他人 — 简短事件描述]
  详细描述（过去时、第三人称）

如果某条用户消息没有重要事件，跳过它。
输出所有值得记住的事件。"""

    messages = [ChatMessage(role="user", content=loose_prompt)]
    result = provider.chat(messages, temperature=0.3)
    print(f"宽松提示词输出：\n{result.content}")


if __name__ == "__main__":
    main()
