# Novel Agent - 智能小说创作助手

多模型支持 + 角色记忆系统 + 多角色剧情引擎

## 快速开始

```bash
# 安装
pip install -e .

# 添加 Provider
novel-agent provider add deepseek --api-key sk-xxx --base-url https://api.deepseek.com --default-model deepseek-chat

# 创建项目
novel-agent project new my-novel

# 创建角色
novel-agent character new --name "主角" --project my-novel

# 初始化剧情世界（可选）
novel-agent plot init -p my-novel

# 开始写作
novel-agent chapter write --project my-novel --chapter "第1章"

# 或者启动 Web UI
novel-agent web run --port 8765
```

## 核心特性

| 特性 | 说明 |
|------|------|
| **多模型支持** | 自由添加任意 OpenAI 兼容 API（DeepSeek/MiniMax/Ollama等） |
| **角色记忆系统** | 三层记忆架构，自动提取 + 向量检索 |
| **世界状态追踪** | 管理场景、事件、角色关系网络 |
| **多角色剧情引擎** | 多个角色 Agent 在共享世界中自主互动 |
| **完整调用日志** | 记录每次 LLM 调用的原始输入/输出和 Token 消耗 |
| **智能上下文管理** | 分层构建 + Token 限制，避免上下文膨胀 |
| **插件系统** | 支持扩展自定义功能 |
| **Web UI** | FastAPI 后端 + REST API |

## CLI 命令

```bash
# Provider 管理
novel-agent provider list              # 列出已注册的 Provider
novel-agent provider add <name> ...    # 添加 Provider
novel-agent provider test <name>       # 测试连接

# 项目管理
novel-agent project new <name>         # 创建新项目
novel-agent project list               # 列出所有项目

# 角色管理
novel-agent character new --name xxx   # 创建角色
novel-agent character list             # 列出角色
novel-agent character show <name>       # 查看角色详情

# 章节写作
novel-agent chapter new -p <proj> -c "第1章"           # 创建章节
novel-agent chapter write -p <proj> -c "第1章"        # 写章节
novel-agent chapter list -p <proj>                    # 列出章节

# 记忆管理
novel-agent memory list -p <proj> -c <name>           # 查看角色记忆

# 剧情引擎
novel-agent plot init -p <proj>                       # 初始化剧情世界
novel-agent plot scene -p <proj> -d "场景描述"         # 运行剧情场景

# Web UI
novel-agent web run --port 8765                       # 启动 Web 服务

# 调用日志
novel-agent logs list                  # 列出调用记录
novel-agent logs stats                 # 统计 Token 消耗
```

## 项目结构

```
my-novel/
├── config.yaml           # 项目配置（Provider 设置）
├── characters/           # 角色卡目录
│   └── 张三.yaml
├── chapters/             # 章节目录
│   ├── 第1章/
│   │   ├── meta.yaml     # 章节元数据
│   │   └── content.md    # 章节正文
│   └── ...
├── memories/             # 角色记忆目录
│   └── 张三-memories.md
├── world/                # 剧情世界（可选）
│   └── plot-world.yaml
└── narrative/            # 剧情记录（自动生成）
    └── story.md
```

## 架构

```
┌─────────────────────────────────────────────────────┐
│                     CLI / Web UI                     │
├─────────────────────────────────────────────────────┤
│  Provider Registry  │  Memory System  │  Plot Engine │
├─────────────────────────────────────────────────────┤
│              Context Engine                          │
│   (CharacterCard + CharacterMemory + WorldState)     │
├─────────────────────────────────────────────────────┤
│   OpenAI   │   DeepSeek   │   MiniMax   │  Ollama   │
└─────────────────────────────────────────────────────┘
```

## 文档

- [SPEC.md](./SPEC.md) - 完整设计规范
- [docs/implementation.md](./docs/implementation.md) - 实现细节
- [docs/provider-guide.md](./docs/provider-guide.md) - Provider 添加指南
- [reference/](./reference/) - 参考资料（SillyTavern/Chatbox/CharMemory）

## 版本

当前版本：0.1.0

所有待开发功能已实现，详见 [docs/implementation.md](./docs/implementation.md)。
