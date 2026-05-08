#!/usr/bin/env python3
"""
测试萨阿黛角色对话 - 记录每次LLM调用的原始输入输出
"""
import sys
sys.path.insert(0, 'src')

from pathlib import Path
from novel_agent.book import Book
from novel_agent.models.factory import get_provider
from novel_agent.session.models import Session, SessionContext, SessionMode, RoleplayConfig
from novel_agent.session.router import SessionOrchestrator
import json

# 10轮对话内容
DIALOGUES = [
    "你好",
    "你今天在读什么书？",
    "你喜欢纪德的《窄门》吗？",
    "你觉得书里的阿莉莎是个怎样的人？",
    "你有喜欢的人吗？",
    "我可以喜欢你吗？",
    "你愿意和我一起去图书馆吗？",
    "我给你带了一个小礼物",
    "你对我是什么感觉？",
    "你愿意做我女朋友吗？",
]

def main():
    output_dir = Path("data/books/草原窄门_v12_final/roleplay_test_萨阿黛_llm_calls")
    output_dir.mkdir(parents=True, exist_ok=True)

    # 加载
    book_path = Path("data/books/草原窄门_v12_final")
    book = Book.load(book_path)
    provider = get_provider("longcat")

    # 配置：5轮触发，保留2条
    roleplay_config = RoleplayConfig(max_history=5, keep_recent=2)
    context = SessionContext(mode=SessionMode.ROLEPLAY, roleplay_config=roleplay_config)
    session = Session(
        book_id=book.id,
        mode=SessionMode.ROLEPLAY,
        model=provider.default_model or provider.name,
        temperature=0.8,
        title="萨阿黛角色对话测试",
        context=context,
    )

    # 包装 provider，拦截所有 chat 调用
    original_chat = provider.chat
    llm_calls = []

    def wrapped_chat(messages, **kwargs):
        # 记录原始输入
        call_record = {
            "messages": [{"role": m.role, "content": m.content} for m in messages],
            "kwargs": kwargs,
        }
        result = original_chat(messages, **kwargs)
        call_record["response"] = result.content
        call_record["error"] = result.error
        llm_calls.append(call_record)
        return result

    provider.chat = wrapped_chat

    orch = SessionOrchestrator(session=session, book=book, provider=provider)
    orch.set_selected_character("萨阿黛")

    # 清空旧分支记忆
    branch_file = book_path / "dialogue_branches" / "萨阿黛_branch.md"
    if branch_file.exists():
        branch_file.unlink()

    print(f"开始测试：max_history={roleplay_config.max_history}, keep_recent={roleplay_config.keep_recent}")
    print(f"输出目录: {output_dir}")
    print("=" * 60)

    for i, user_input in enumerate(DIALOGUES, 1):
        print(f"\n--- 第{i}/10轮 ---")
        print(f"用户: {user_input}")

        result = orch.process(user_input)
        reply = result.response.strip()

        print(f"萨阿黛: {reply[:100]}..." if len(reply) > 100 else f"萨阿黛: {reply}")
        print(f"消息计数: {session.context.roleplay_message_count}/{roleplay_config.max_history}")

    # 保存所有LLM调用记录
    calls_file = output_dir / "llm_calls.json"
    with open(calls_file, 'w', encoding='utf-8') as f:
        json.dump(llm_calls, f, ensure_ascii=False, indent=2)

    # 保存可读的调用记录
    readable_file = output_dir / "llm_calls_readable.txt"
    with open(readable_file, 'w', encoding='utf-8') as f:
        for i, call in enumerate(llm_calls, 1):
            f.write(f"\n{'='*80}\n")
            f.write(f"LLM调用 #{i}\n")
            f.write(f"{'='*80}\n")
            f.write(f"\n--- Input ---\n")
            for j, msg in enumerate(call["messages"], 1):
                role = msg.get("role", "")
                content = msg.get("content", "")
                f.write(f"\n[消息{j} - {role}]\n")
                f.write(content)
                f.write("\n")
            f.write(f"\n--- Output ---\n")
            f.write(call.get("response", "") or f"[Error: {call.get('error')}]")
            f.write("\n")

    # 保存分支记忆
    branch_content = ""
    if branch_file.exists():
        with open(branch_file, 'r', encoding='utf-8') as f:
            branch_content = f.read()

    branch_out = output_dir / "萨阿黛_branch_final.md"
    with open(branch_out, 'w', encoding='utf-8') as f:
        f.write(branch_content)

    print(f"\n{'='*60}")
    print(f"测试完成")
    print(f"LLM调用次数: {len(llm_calls)}")
    print(f"输出文件:")
    print(f"  {calls_file}")
    print(f"  {readable_file}")
    print(f"  {branch_out}")


if __name__ == "__main__":
    main()
