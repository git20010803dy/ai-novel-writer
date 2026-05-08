#!/usr/bin/env python3
"""调试压缩功能 - 直接调用 compress_and_save 并打印原始输出"""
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
    orch.set_selected_character("萨阿黛")

    # 清空分支记忆
    branch_file = book_path / "dialogue_branches" / "萨阿黛_branch.md"
    if branch_file.exists():
        branch_file.unlink()

    # 3轮对话
    dialogues = [
        "我有件事想告诉你，其实我喜欢你很久了",
        "对了，这是我亲手做的护身符，送给你",
        "你愿意做我女朋友吗？",
    ]

    for i, user_input in enumerate(dialogues, 1):
        print(f"\n--- 第{i}轮 ---")
        print(f"用户: {user_input}")
        result = orch.process(user_input)
        print(f"萨阿黛: {result.response[:150]}...")
        print(f"消息计数: {session.context.roleplay_message_count}")

    # 检查分支记忆
    print(f"\n--- 分支记忆文件 ---")
    if branch_file.exists():
        with open(branch_file, 'r', encoding='utf-8') as f:
            print(f.read())
    else:
        print("(无)")

    # 直接调用 compress_and_save，打印原始输出
    print(f"\n--- 直接调用压缩 ---")
    all_history = session.get_history()
    print(f"当前历史共 {len(all_history)} 条消息:")
    for msg in all_history:
        print(f"  [{msg.get('role','')}] {msg.get('content','')[:80]}...")

    # 手动调用压缩，打印原始 LLM 输出
    print(f"\n--- 压缩原始输出 ---")
    extractor = orch.extractor
    history_lines = []
    for msg in all_history:
        role = msg.get("role", "")
        content = msg.get("content", "")
        if role == "user":
            history_lines.append(f"【用户】：{content}")
        else:
            char_name = msg.get("char_name", "萨阿黛")
            history_lines.append(f"【{char_name}】：{content}")

    history_text = "\n".join(history_lines)

    # 构建压缩提示词（打印出来）
    from novel_agent.models.provider import ChatMessage

    existing_memories = orch.branch_manager.get_all_memories("萨阿黛")
    if existing_memories:
        memory_context = f"""===== 已有记忆（对比参考，不要重复）=====
{existing_memories}
===== 已有记忆结束 ====="""
    else:
        memory_context = "（该角色暂无历史记忆）"

    cc = book.get_character("萨阿黛")
    char_card_context = f"""===== 角色卡（基本信息，不要重复提取）=====
角色名：{cc.name}
角色设定：{cc.role}。{cc.personality}
说话方式：{cc.speech_style or '无特殊要求'}
===== 角色卡结束 ====="""

    extract_prompt = f"""# 角色记忆压缩任务

## 任务

从对话历史中提取角色 **萨阿黛** 的重要事件，与已有记忆对比后，输出需要更新的记忆。

## 核心原则

1. **Mem0 规则：只从用户消息中提取** — 角色说的话是"反应"，用户说的话才是"事件"
2. **重要性评分** — 情感越强烈的事件越重要
3. **去重** — 与已有记忆重复的不重复提取

## 重要性等级

| 等级 | 描述 | 示例 |
|------|------|------|
| emotion_high | 强烈的情感体验，会长期记住 | 告白、离别、冲突、被感动、被刺痛 |
| emotion_medium | 关系变化、重要的承诺或决定 | 答应做某事、关系变亲近、收到礼物 |
| emotion_low | 一般事件，可记可不记 | 日常寒暄、天气讨论 |

---

{char_card_context}

{memory_context}

---

## 对话历史

{history_text}

---

## 输出格式

对每条新记忆，输出：

**[操作类型]** **[重要性等级]**
- [角色, 他人 — 简短描述]
  叙事性描述（过去时、第三人称，已发生的事实）

**[操作类型]** 为以下之一：
- **ADD**：新事件，追加到记忆中
- **UPDATE**：对已有记忆的补充（如角色之前收到礼物，现在送出回礼）
- **NO_CHANGE**：没有新增或更新

**注意**：
- UPDATE 时，在"简短描述"行标注 `[UPDATE: 已有记忆的描述]`
- 如果只是重复已有记忆的内容，输出 NO_CHANGE
- 最多输出 5 条（优先 emotion_high）
- 如果没有值得记住的事件，输出：NO_MEMORY

只输出记忆内容，不要加任何解释。"""

    print("=== 压缩提示词 ===")
    print(extract_prompt[:3000])
    print("...")

    # 调用 LLM
    messages = [ChatMessage(role="user", content=extract_prompt)]
    result = provider.chat(messages, temperature=0.3)
    print(f"\n=== LLM 原始输出 ===")
    print(result.content)


if __name__ == "__main__":
    main()
