"""Novel Agent CLI 入口点"""

import click
from rich.console import Console

from novel_agent.cli import cli

console = Console()


def main():
    """Novel Agent - 智能小说创作助手"""
    cli()


if __name__ == "__main__":
    main()
