"""CLI 命令定义"""

import click
from rich.console import Console
from rich.table import Table
from rich import print as rprint

from novel_agent.config import get_provider_registry, ProviderConfig, DEFAULT_PROVIDERS_FILE
from novel_agent.models.factory import get_provider, list_providers, register_provider
from novel_agent.models.provider import BaseProvider
from novel_agent.logs.logger import get_logger

console = Console()


@click.group()
@click.version_option(version="0.1.0")
def cli():
    """Novel Agent - 智能小说创作助手"""
    pass


# ============ Web 命令 ============

@cli.group()
def web():
    """Web UI 管理"""
    pass


@web.command("start")
@click.option("--host", default="0.0.0.0", help="主机地址")
@click.option("--port", default=8765, help="端口")
@click.option("--static-dir", default=None, help="静态文件目录")
def web_start(host: str, port: int, static_dir: str):
    """启动 Web UI 服务器"""
    from novel_agent.web.server import run_server
    from pathlib import Path

    static = Path(static_dir) if static_dir else None
    console.print(f"[cyan]启动 Web UI 服务器: http://{host}:{port}[/cyan]")
    run_server(host=host, port=port, static_dir=static)


# ============ Provider 命令 ============

@cli.group()
def provider():
    """模型提供商管理"""
    pass


@provider.command("list")
def provider_list():
    """列出已注册的 Provider"""
    registry = get_provider_registry()
    providers = registry.list_all()
    
    if not providers:
        console.print("[yellow]暂无已注册的 Provider[/yellow]")
        console.print("使用 `provider add` 添加新的 Provider")
        return
    
    table = Table(title="已注册的 Providers")
    table.add_column("名称", style="cyan")
    table.add_column("状态", style="green")
    table.add_column("API Host", style="blue")
    table.add_column("模型数", style="magenta")
    
    for name, config in providers.items():
        status = "✅ 启用" if config.enabled else "❌ 禁用"
        host = config.base_url or "-"
        models_count = str(len(config.models)) if config.models else "-"
        table.add_row(name, status, host, models_count)
    
    console.print(table)


@provider.command("add")
@click.argument("name")
@click.option("--api-key", "-k", required=True, help="API Key")
@click.option("--base-url", "-b", required=True, help="API Base URL")
@click.option("--models", "-m", multiple=True, help="可用模型列表")
def provider_add(name: str, api_key: str, base_url: str, models: tuple):
    """添加新的 Provider"""
    console.print(f"[cyan]添加 Provider: {name}[/cyan]")
    
    # 验证连接
    try:
        temp_provider = get_provider(
            name="temp",
            api_key=api_key,
            base_url=base_url,
        )
        
        if temp_provider:
            success, msg = temp_provider.test_connection()
            if success:
                console.print(f"[green]✅ {msg}[/green]")
            else:
                console.print(f"[yellow]⚠️ {msg}[/yellow]")
        
        # 获取模型列表
        model_list = list(models) if models else []
        if not model_list and temp_provider:
            discovered = temp_provider.list_models()
            if discovered:
                model_list = discovered[:10]  # 最多取 10 个
        
    except Exception as e:
        console.print(f"[red]❌ 连接测试失败: {e}[/red]")
        return
    
    # 保存配置
    config = ProviderConfig(
        name=name,
        api_key=api_key,
        base_url=base_url,
        models=model_list,
        enabled=True,
    )
    
    registry = get_provider_registry()
    registry.add(config)
    
    console.print(f"[green]✅ Provider '{name}' 已添加[/green]")


@provider.command("remove")
@click.argument("name")
def provider_remove(name: str):
    """删除 Provider"""
    registry = get_provider_registry()
    
    if name in ("openai", "deepseek", "minimax", "ollama"):
        console.print(f"[yellow]⚠️ 内置 Provider '{name}' 无法删除[/yellow]")
        return
    
    if registry.remove(name):
        console.print(f"[green]✅ Provider '{name}' 已删除[/green]")
    else:
        console.print(f"[red]❌ Provider '{name}' 不存在[/red]")


@provider.command("test")
@click.argument("name")
def provider_test(name: str):
    """测试 Provider 连接"""
    registry = get_provider_registry()
    config = registry.get(name)
    
    if not config:
        console.print(f"[red]❌ Provider '{name}' 不存在[/red]")
        return
    
    provider_instance = get_provider(name, api_key=config.api_key, base_url=config.base_url)
    
    if provider_instance:
        success, msg = provider_instance.test_connection()
        if success:
            console.print(f"[green]✅ {msg}[/green]")
        else:
            console.print(f"[red]❌ {msg}[/red]")
    else:
        console.print(f"[red]❌ 无法创建 Provider 实例[/red]")


# ============ Logs 命令 ============

@cli.group()
def logs():
    """调用日志管理"""
    pass


@logs.command("list")
@click.option("--recent", "-n", default=10, help="显示最近 N 条记录")
@click.option("--provider", "-p", help="按 Provider 筛选")
def logs_list(recent: int, provider: str):
    """查看调用记录"""
    logger = get_logger()
    entries = logger.query(provider=provider, limit=recent)
    
    if not entries:
        console.print("[yellow]暂无调用记录[/yellow]")
        return
    
    table = Table(title=f"最近 {len(entries)} 条调用记录")
    table.add_column("时间", style="cyan", width=20)
    table.add_column("Provider", style="green")
    table.add_column("Model", style="blue")
    table.add_column("Tokens", style="magenta")
    table.add_column("延迟", style="yellow")
    table.add_column("状态", style="red")
    
    for entry in entries:
        tokens_str = ""
        if entry.tokens:
            tokens_str = f"{entry.tokens.get('total_tokens', 0)}"
        
        status = "✅" if entry.status == "success" else "❌"
        table.add_row(
            entry.timestamp[:19],
            entry.provider,
            entry.model,
            tokens_str,
            f"{entry.latency_ms}ms",
            status,
        )
    
    console.print(table)


@logs.command("stats")
@click.option("--from-date", help="开始日期 (YYYY-MM-DD)")
@click.option("--to-date", help="结束日期 (YYYY-MM-DD)")
def logs_stats(from_date: str, to_date: str):
    """统计 Token 消耗"""
    logger = get_logger()
    stats = logger.stats(from_date=from_date, to_date=to_date)
    
    console.print(f"\n📊 Token 消耗统计", style="bold cyan")
    console.print(f"{'=' * 40}")
    
    console.print(f"总调用次数:     {stats['total_calls']} 次")
    console.print(f"总 Prompt:      {stats['total_prompt_tokens']:,} tokens")
    console.print(f"总 Completion:  {stats['total_completion_tokens']:,} tokens")
    console.print(f"总消耗:         {stats['total_tokens']:,} tokens")
    
    if stats["by_provider"]:
        console.print(f"\n按 Provider 分布:")
        for name, data in stats["by_provider"].items():
            console.print(f"  {name}: {data['total']:,} tokens ({data['calls']}次)")
    
    if stats["by_model"]:
        console.print(f"\n按 Model 分布:")
        for name, data in stats["by_model"].items():
            console.print(f"  {name}: {data['total']:,} tokens ({data['calls']}次)")


# ============ 项目命令 ============

@cli.group()
def project():
    """项目管理"""
    pass


@project.command("init")
@click.argument("name")
@click.option("--title", "-t", default=None, help="书名标题")
@click.option("--genre", "-g", default="小说", help="题材类型")
@click.option("--description", "-d", default="", help="简介")
def project_init(name: str, title: str, genre: str, description: str):
    """初始化新项目（书）"""
    from pathlib import Path
    
    work_dir = Path("/mnt/e/works_wsl2_hermes")
    book_dir = work_dir / "books" / name
    
    if book_dir.exists():
        console.print(f"[yellow]⚠️ 项目 '{name}' 已存在[/yellow]")
        return
    
    book_dir.mkdir(parents=True, exist_ok=True)
    
    # 创建目录结构
    (book_dir / "characters").mkdir()
    (book_dir / "world").mkdir()
    (book_dir / "chapters").mkdir()
    (book_dir / "scenes").mkdir()
    
    # 创建 book.yaml
    from novel_agent.book import Book
    book = Book.create(
        title=title or name,
        genre=genre,
        description=description,
        path=book_dir,
    )
    
    console.print(f"[green]✅ 项目 '{name}' 已创建: {book_dir}[/green]")
    console.print(f"   书名: {book.title}")
    console.print(f"   题材: {book.genre}")


# ============ 书本命令 ============

@cli.group()
def book():
    """书本管理"""
    pass


@book.command("list")
@click.option("--path", "-p", default="/mnt/e/works_wsl2_hermes/books", help="书本目录")
def book_list(path: str):
    """列出所有书本"""
    from pathlib import Path
    from rich.table import Table
    
    books_dir = Path(path)
    if not books_dir.exists():
        console.print(f"[yellow]目录不存在: {books_dir}[/yellow]")
        return
    
    table = Table(title="书本列表")
    table.add_column("名称", style="cyan")
    table.add_column("书名", style="green")
    table.add_column("题材", style="blue")
    table.add_column("角色", style="magenta")
    table.add_column("章节", style="yellow")
    
    for book_dir in sorted(books_dir.iterdir()):
        if book_dir.is_dir():
            book_file = book_dir / "book.yaml"
            if book_file.exists():
                with open(book_file, "r", encoding="utf-8") as f:
                    data = yaml.safe_load(f) or {}
                
                chars = len(list((book_dir / "characters").glob("*.yaml"))) if (book_dir / "characters").exists() else 0
                chapters = len(list((book_dir / "chapters").glob("*.yaml"))) if (book_dir / "chapters").exists() else 0
                
                table.add_row(
                    book_dir.name,
                    data.get("title", ""),
                    data.get("genre", ""),
                    str(chars),
                    str(chapters),
                )
    
    console.print(table)


@book.command("info")
@click.argument("name")
@click.option("--path", "-p", default="/mnt/e/works_wsl2_hermes/books", help="书本目录")
def book_info(name: str, path: str):
    """查看书本详情"""
    from novel_agent.book import Book
    
    book_dir = Path(path) / name
    if not book_dir.exists():
        console.print(f"[red]书本不存在: {name}[/red]")
        return
    
    book = Book.load(book_dir)
    info = book.get_info()
    
    console.print(f"\n[bold cyan]📚 {book.title}[/bold cyan]")
    console.print(f"   ID: {book.id}")
    console.print(f"   题材: {book.genre}")
    console.print(f"   简介: {book.description or '暂无'}")
    console.print(f"   角色数: {info['characters_count']}")
    console.print(f"   章节数: {info['chapters_count']}")
    console.print(f"   场景数: {info['scenes_count']}")
    console.print(f"   创建: {book.created_at}")
    console.print(f"   更新: {book.updated_at}")
    
    if book.list_characters():
        console.print(f"\n[bold]角色列表:[/bold]")
        for char_name in book.list_characters():
            console.print(f"   - {char_name}")


@book.command("scene")
@click.argument("name")
@click.option("--description", "-d", required=True, help="场景描述")
@click.option("--turns", "-t", default=5, help="回合数")
@click.option("--provider", "-p", default="longcat", help="模型提供商")
@click.option("--path", default="/mnt/e/works_wsl2_hermes/books", help="书本目录")
def book_scene(name: str, description: str, turns: int, provider: str, path: str):
    """运行场景"""
    from novel_agent.book import Book
    from novel_agent.models.factory import get_provider
    
    book_dir = Path(path) / name
    if not book_dir.exists():
        console.print(f"[red]书本不存在: {name}[/red]")
        return
    
    book = Book.load(book_dir)
    llm_provider = get_provider(provider)
    
    if not book.list_characters():
        console.print("[yellow]书本暂无角色，请先添加角色[/yellow]")
        return
    
    console.print(f"[cyan]运行场景: {description[:50]}...[/cyan]")
    console.print(f"[cyan]回合数: {turns}[/cyan]")
    
    # 初始化世界
    if not book.world:
        book.init_world()
    
    # 初始化引擎
    book.init_engine(llm_provider)
    
    # 运行场景
    result = book.run_scene(description, max_turns=turns)
    
    console.print(f"\n[green]✅ 场景完成[/green]")
    console.print(f"   行动数: {len(result.actions)}")
    console.print(f"   世界事件: {len(result.world_events)}")
    console.print(f"   叙述长度: {len(result.narrative)} 字")
    
    # 保存结果
    scenes_dir = book_dir / "scenes"
    scene_file = scenes_dir / f"scene_{datetime.now().strftime('%Y%m%d_%H%M%S')}.md"
    scene_file.parent.mkdir(exist_ok=True)
    scene_file.write_text(result.narrative, encoding="utf-8")
    console.print(f"   已保存: {scene_file}")


@book.command("chapter")
@click.argument("name")
@click.option("--title", "-t", required=True, help="章节标题")
@click.option("--overview", "-o", required=True, help="章节概述")
@click.option("--character", "-c", required=True, help="主角角色名")
@click.option("--style", "-s", default="", help="写作风格")
@click.option("--provider", "-p", default="longcat", help="模型提供商")
@click.option("--path", default="/mnt/e/works_wsl2_hermes/books", help="书本目录")
def book_chapter(name: str, title: str, overview: str, character: str, style: str, provider: str, path: str):
    """写章节"""
    from novel_agent.book import Book
    from novel_agent.models.factory import get_provider
    from datetime import datetime
    
    book_dir = Path(path) / name
    if not book_dir.exists():
        console.print(f"[red]书本不存在: {name}[/red]")
        return
    
    book = Book.load(book_dir)
    llm_provider = get_provider(provider)
    
    if character not in book.characters:
        console.print(f"[red]角色不存在: {character}[/red]")
        console.print(f"可用角色: {', '.join(book.list_characters())}")
        return
    
    console.print(f"[cyan]写章节: {title}[/cyan]")
    console.print(f"[cyan]主角: {character}[/cyan]")
    
    chapter = book.write_chapter(
        chapter_title=title,
        chapter_overview=overview,
        character_name=character,
        writing_style=style,
        provider=llm_provider,
    )
    
    console.print(f"\n[green]✅ 章节完成[/green]")
    console.print(f"   章节ID: {chapter.chapter_id}")
    console.print(f"   叙述长度: {len(chapter.narrative)} 字")
    console.print(f"   提取记忆: {len(chapter.memories)} 条")
    
    # 保存章节
    chapters_dir = book_dir / "chapters"
    chapter_file = chapters_dir / f"{title}.md"
    chapters_dir.mkdir(exist_ok=True)
    chapter_file.write_text(chapter.narrative, encoding="utf-8")
    console.print(f"   已保存: {chapter_file}")


@book.command("character")
@click.argument("name")
@click.argument("action")  # add / remove / list
@click.option("--char-name", "-c", help="角色名称")
@click.option("--char-file", "-f", help="角色文件路径(.yaml)")
@click.option("--path", "-p", default="/mnt/e/works_wsl2_hermes/books", help="书本目录")
def book_character(name: str, action: str, char_name: str, char_file: str, path: str):
    """书本角色管理 (add/remove/list)"""
    from pathlib import Path
    from novel_agent.book import Book
    from novel_agent.memory.character import CharacterCard
    
    book_dir = Path(path) / name
    if not book_dir.exists():
        console.print(f"[red]书本不存在: {name}[/red]")
        return
    
    book = Book.load(book_dir)
    
    if action == "list":
        chars = book.list_characters()
        if chars:
            console.print(f"[bold]角色列表 ({len(chars)}):[/bold]")
            for c in chars:
                console.print(f"   - {c}")
        else:
            console.print("[yellow]暂无角色[/yellow]")
    
    elif action == "add":
        if not char_name:
            console.print("[red]需要 --char-name[/red]")
            return
        
        # 从文件加载角色
        chars_dir = book_dir / "characters"
        char_path = Path(char_file) if char_file else (chars_dir / f"{char_name}.yaml")
        
        if not char_path.exists():
            console.print(f"[red]角色文件不存在: {char_path}[/red]")
            return
        
        char = CharacterCard.from_yaml(char_path)
        book.add_character(char)
        
        # 保存角色到书本目录
        chars_dir.mkdir(exist_ok=True)
        dest_path = chars_dir / f"{char.name}.yaml"
        char.to_yaml(dest_path)
        
        console.print(f"[green]✅ 已添加角色: {char.name}[/green]")
        console.print(f"   保存到: {dest_path}")
    
    elif action == "remove":
        if not char_name:
            console.print("[red]需要 --char-name[/red]")
            return
        
        chars_dir = book_dir / "characters"
        char_path = chars_dir / f"{char_name}.yaml"
        
        if char_path.exists():
            char_path.unlink()
            console.print(f"[green]✅ 已移除角色: {char_name}[/green]")
        else:
            console.print(f"[yellow]角色文件不存在: {char_name}[/yellow]")


# ============ 角色命令 ============

@cli.group()
def character():
    """角色管理"""
    pass


@character.command("new")
@click.option("--name", "-n", required=True, help="角色名称")
@click.option("--role", "-r", default="主角", help="角色定位 (主角/配角/反派)")
@click.option("--project", "-p", default=".", help="项目目录")
def character_new(name: str, role: str, project: str):
    """创建新角色"""
    from pathlib import Path
    import yaml
    
    project_dir = Path(project)
    characters_dir = project_dir / "characters"
    characters_dir.mkdir(exist_ok=True)
    
    char_file = characters_dir / f"{name}.yaml"
    
    if char_file.exists():
        console.print(f"[yellow]⚠️ 角色 '{name}' 已存在[/yellow]")
        return
    
    # 角色卡模板
    char_data = {
        "name": name,
        "role": role,
        "base": {
            "age": "?",
            "gender": "?",
            "appearance": "待补充",
            "personality": "待补充",
            "background": "待补充",
        },
        "speech": {
            "style": "待定",
            "vocabulary": "待定",
            "sentence_patterns": "待定",
            "dialogue_examples": [],
        },
        "relationships": [],
        "state": {
            "location": "待定",
            "mood": "待定",
            "goal": "待定",
            "recent_events": [],
        },
        "core_traits": [],
        "abilities": [],
    }
    
    with open(char_file, "w", encoding="utf-8") as f:
        yaml.dump(char_data, f, allow_unicode=True, default_flow_style=False)
    
    console.print(f"[green]✅ 角色 '{name}' 已创建: {char_file}[/green]")


@character.command("list")
@click.option("--project", "-p", default=".", help="项目目录")
def character_list(project: str):
    """列出项目中的角色"""
    from pathlib import Path
    import yaml
    
    project_dir = Path(project)
    characters_dir = project_dir / "characters"
    
    if not characters_dir.exists():
        console.print("[yellow]暂无角色[/yellow]")
        return
    
    char_files = list(characters_dir.glob("*.yaml"))
    
    if not char_files:
        console.print("[yellow]暂无角色[/yellow]")
        return
    
    table = Table(title="角色列表")
    table.add_column("名称", style="cyan")
    table.add_column("定位", style="green")
    table.add_column("状态", style="blue")
    
    for char_file in char_files:
        with open(char_file, "r", encoding="utf-8") as f:
            data = yaml.safe_load(f)
            name = data.get("name", char_file.stem)
            role = data.get("role", "?")
            state = data.get("state", {})
            location = state.get("location", "?") if state else "?"
            table.add_row(name, role, location)
    
    console.print(table)


# ============ Chapter 命令 ============

@cli.group()
def chapter():
    """章节管理"""
    pass


@chapter.command("list")
@click.option("--project", "-p", default=".", help="项目目录")
def chapter_list(project: str):
    """列出章节"""
    from pathlib import Path
    
    project_dir = Path(project)
    chapters_dir = project_dir / "chapters"
    
    if not chapters_dir.exists():
        console.print("[yellow]暂无章节[/yellow]")
        return
    
    md_files = list(chapters_dir.glob("*.md"))
    
    if not md_files:
        console.print("[yellow]暂无章节[/yellow]")
        return
    
    table = Table(title="章节列表")
    table.add_column("文件", style="cyan")
    table.add_column("大小", style="green")
    table.add_column("修改时间", style="blue")
    
    for md_file in sorted(md_files):
        size = md_file.stat().st_size
        mtime = md_file.stat().st_mtime
        from datetime import datetime
        mtime_str = datetime.fromtimestamp(mtime).strftime("%Y-%m-%d %H:%M")
        table.add_row(md_file.name, f"{size:,} bytes", mtime_str)
    
    console.print(table)


@chapter.command("write")
@click.option("--project", "-p", default=".", help="项目目录")
@click.option("--chapter", "-c", required=True, help="章节名称")
@click.option("--character", default=None, help="主角名称")
@click.option("--provider", default=None, help="使用的 Provider")
@click.option("--model", default=None, help="使用的模型")
@click.option("--style", default="", help="写作风格要求")
def chapter_write(project: str, chapter: str, character: str, provider: str, model: str, style: str):
    """
    写章节 - 完整的写作测试流程
    """
    from pathlib import Path
    import yaml

    project_dir = Path(project)

    # 1. 加载配置
    config_file = project_dir / "config.yaml"
    if not config_file.exists():
        console.print(f"[red]❌ 项目配置不存在: {config_file}[/red]")
        return

    with open(config_file, "r", encoding="utf-8") as f:
        config = yaml.safe_load(f)

    # 2. 获取或创建 Provider
    from novel_agent.models.factory import get_provider
    from novel_agent.config import get_provider_registry

    registry = get_provider_registry()
    if provider:
        provider_config = registry.get(provider)
        if not provider_config:
            console.print(f"[red]❌ Provider '{provider}' 不存在[/red]")
            return
        llm_provider = get_provider(provider, api_key=provider_config.api_key)
    else:
        default_provider_name = config.get("provider", "deepseek")
        provider_config = registry.get(default_provider_name)
        if not provider_config:
            console.print(f"[red]❌ 默认 Provider '{default_provider_name}' 不存在[/red]")
            return
        llm_provider = get_provider(default_provider_name, api_key=provider_config.api_key)

    if not llm_provider:
        console.print(f"[red]❌ 无法创建 Provider[/red]")
        return

    console.print(f"[cyan]使用 Provider: {llm_provider.name}[/cyan]")

    # 3. 加载角色
    char_name = character or config.get("main_character")
    if not char_name:
        console.print("[yellow]⚠️ 未指定角色，使用 --character 指定[/yellow]")
        characters_dir = project_dir / "characters"
        if characters_dir.exists():
            char_files = list(characters_dir.glob("*.yaml"))
            if char_files:
                char_name = char_files[0].stem
                console.print(f"[cyan]使用角色: {char_name}[/cyan]")

    if not char_name:
        console.print("[red]❌ 未找到角色[/red]")
        return

    char_file = project_dir / "characters" / f"{char_name}.yaml"
    if not char_file.exists():
        console.print(f"[red]❌ 角色文件不存在: {char_file}[/red]")
        return

    from novel_agent.memory.character import CharacterCard, CharacterMemory
    char_card = CharacterCard.from_yaml(char_file)

    # 4. 加载角色记忆
    memories_dir = project_dir / "memories"
    memories_dir.mkdir(exist_ok=True)
    memory_file = memories_dir / f"{char_name}-memories.md"
    char_memory = CharacterMemory(char_name, memory_file)

    console.print(f"[green]✅ 已加载角色: {char_name}[/green]")

    # 5. 加载世界状态
    world_file = project_dir / "world" / "world-state.yaml"
    from novel_agent.world.state import WorldState
    world_state = WorldState(world_file)

    # 6. 询问章节概述
    console.print(f"\n[cyan]📝 请输入章节概述 (输入 /end 结束输入):[/cyan]")
    overview_lines = []
    while True:
        try:
            line = input()
            if line.strip() == "/end":
                break
            overview_lines.append(line)
        except EOFError:
            break

    overview = "\n".join(overview_lines)
    if not overview.strip():
        console.print("[yellow]⚠️ 章节概述为空[/yellow]")
        overview = f"这是{chapter}的内容"

    console.print(f"[cyan]📊 章节概述长度: {len(overview)} 字符[/cyan]")

    # 7. 开始写作
    from novel_agent.chapter.writer import ChapterWriter

    writer = ChapterWriter(
        provider=llm_provider,
        character=char_card,
        memory=char_memory,
        world=world_state,
        output_dir=project_dir / "chapters",
    )

    def on_progress(msg: str):
        console.print(f"  [dim]{msg}[/dim]")

    console.print(f"\n[cyan]✍️ 开始写作...[/cyan]")
    try:
        content = writer.write_chapter(
            chapter_title=chapter,
            chapter_overview=overview,
            writing_style=style,
            on_progress=on_progress,
        )

        console.print(f"\n[green]✅ 章节写作完成! ({len(content)} 字符)[/green]")

        # 8. 保存章节
        save_path = writer.save_chapter(chapter, content, overview)
        console.print(f"[green]✅ 章节已保存: {save_path}[/green]")

        # 9. 显示记忆提取结果
        if char_memory.blocks:
            console.print(f"\n[cyan]📚 角色记忆 (共 {len(char_memory.blocks)} 个记忆块):[/cyan]")
            for block in char_memory.blocks[-3:]:
                console.print(f"  [{block.chapter}] {block.content[:100]}...")

    except Exception as e:
        console.print(f"[red]❌ 写作失败: {e}[/red]")
        import traceback
        traceback.print_exc()


# ============ Memory 命令 ============

@cli.group()
def memory():
    """记忆管理"""
    pass


@memory.command("list")
@click.option("--project", "-p", default=".", help="项目目录")
@click.option("--character", "-c", required=True, help="角色名称")
def memory_list(project: str, character: str):
    """查看角色的记忆"""
    from pathlib import Path

    project_dir = Path(project)
    memories_dir = project_dir / "memories"
    memory_file = memories_dir / f"{character}-memories.md"

    if not memory_file.exists():
        console.print(f"[yellow]暂无记忆文件: {memory_file}[/yellow]")
        return

    with open(memory_file, "r", encoding="utf-8") as f:
        content = f.read()

    console.print(f"\n[cyan]📚 {character} 的记忆:[/cyan]")
    console.print(content)


# ============ Plot 命令 ============

@cli.group()
def plot():
    """多角色剧情引擎"""
    pass


@plot.command("init")
@click.option("--project", "-p", default=".", help="项目目录")
def plot_init(project: str):
    """初始化剧情世界"""
    from pathlib import Path

    project_dir = Path(project)
    world_dir = project_dir / "world"
    world_dir.mkdir(exist_ok=True)

    world_file = world_dir / "plot-world.yaml"

    if world_file.exists():
        console.print(f"[yellow]⚠️ 剧情世界已存在: {world_file}[/yellow]")
        return

    # 创建默认世界
    world_data = {
        "locations": [
            {"id": "town_square", "name": "城镇广场", "description": "繁华的城镇广场", "characters_present": []},
            {"id": "inn", "name": "酒馆", "description": "热闹的酒馆", "characters_present": []},
            {"id": "forest_path", "name": "林间小路", "description": "幽静的小路", "characters_present": []},
        ],
        "events": [],
        "current_time": "第1天",
        "timeline_position": 0,
    }

    import yaml
    with open(world_file, "w", encoding="utf-8") as f:
        yaml.dump(world_data, f, allow_unicode=True, default_flow_style=False)

    console.print(f"[green]✅ 剧情世界已创建: {world_file}[/green]")


@plot.command("scene")
@click.option("--project", "-p", default=".", help="项目目录")
@click.option("--description", "-d", required=True, help="场景描述")
@click.option("--provider", default=None, help="使用的 Provider")
def plot_scene(project: str, description: str, provider: str):
    """运行一个剧情场景"""
    from pathlib import Path
    import yaml

    project_dir = Path(project)

    # 加载项目配置
    config_file = project_dir / "config.yaml"
    if config_file.exists():
        with open(config_file, "r", encoding="utf-8") as f:
            config = yaml.safe_load(f)
    else:
        config = {}

    # 获取 Provider
    from novel_agent.models.factory import get_provider
    from novel_agent.config import get_provider_registry

    registry = get_provider_registry()
    if provider:
        provider_config = registry.get(provider)
    else:
        default_provider_name = config.get("provider", "deepseek")
        provider_config = registry.get(default_provider_name)

    if not provider_config:
        console.print("[red]❌ 没有可用的 Provider[/red]")
        return

    llm_provider = get_provider(provider_config.name, api_key=provider_config.api_key)
    if not llm_provider:
        console.print("[red]❌ 无法创建 Provider[/red]")
        return

    # 加载世界
    world_file = project_dir / "world" / "plot-world.yaml"
    from novel_agent.plot.world import PlotWorld
    world = PlotWorld(world_file)

    # 加载角色
    characters_dir = project_dir / "characters"
    from novel_agent.plot.engine import PlotEngine
    from novel_agent.memory.character import CharacterCard, CharacterMemory

    engine = PlotEngine(
        world=world,
        provider=llm_provider,
        project_dir=project_dir,
    )

    # 添加所有角色到引擎
    for char_file in characters_dir.glob("*.yaml"):
        char = CharacterCard.from_yaml(char_file)
        memory_file = project_dir / "memories" / f"{char.name}-memories.md"
        memory = CharacterMemory(char.name, memory_file)
        engine.add_character(char, memory)

    console.print(f"[cyan]场景: {description}[/cyan]")
    console.print("[dim]运行中...[/dim]\n")

    def on_turn(agent_id: str, action):
        console.print(f"  [yellow]{agent_id}[/yellow]: {action.description[:80]}...")

    result = engine.run_scene(description, max_turns=3, on_turn=on_turn)

    console.print(f"\n[green]✅ 场景完成[/green]")
    console.print(f"\n[cyan]📖 叙述:[/cyan]")
    console.print(result.narrative)

    # 保存剧情
    output = engine.save_narrative()
    console.print(f"\n[dim]剧情已保存: {output}[/dim]")


if __name__ == "__main__":
    cli()
