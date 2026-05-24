# Novel Agent - 智能小说创作助手

## 1. 项目概述

**项目名称：** Novel Agent  
**项目类型：** Python CLI 应用 + Web UI（可选）  
**核心功能：** 多模型支持的小说创作助手，具备角色记忆系统和智能上下文管理  
**目标用户：** 网文作者、小说创作者、需要 AI 辅助长篇创作的人群

---

## 2. 核心痛点与解决思路

| 痛点 | 现状 | 解决思路 |
|------|------|----------|
| **上下文膨胀** | 多轮对话后 token 消耗爆炸 | 智能上下文压缩 + 选择性记忆提取 |
| **细节丢失** | 会话久了角色/剧情前后矛盾 | 三层记忆系统：角色卡 + 角色记忆 + 世界状态 |
| **多模型切换** | 不同场景需要不同模型 | Provider 架构，用户自由添加任意 OpenAI 兼容 API |
| **日志黑盒** | 不知道 AI 实际收到了什么 | 完整记录每次调用的原始输入/输出和 token 消耗 |

---

## 3. 系统架构

```
┌─────────────────────────────────────────────────────────┐
│                      User (用户)                         │
└────────────────────────┬────────────────────────────────┘
                         │
                         ▼
┌─────────────────────────────────────────────────────────┐
│                   CLI / Web UI                          │
│  - 章节管理命令                                         │
│  - 角色管理命令                                         │
│  - 世界状态命令                                         │
└────────────────────────┬────────────────────────────────┘
                         │
                         ▼
┌─────────────────────────────────────────────────────────┐
│                   Context Engine                        │
│  - 角色记忆提取 (Character Memory Extraction)            │
│  - 世界状态更新 (World State Update)                    │
│  - 上下文构建 (Context Building)                        │
│  - 重要性评估 (Importance Scoring)                      │
│  - 遗忘机制 (Forgetting Mechanism)                     │
└────────────────────────┬────────────────────────────────┘
                         │
                         ▼
┌─────────────────────────────────────────────────────────┐
│                 Model Provider Layer                     │
│  ┌──────────┐  ┌──────────┐  ┌──────────┐             │
│  │ OpenAI   │  │ DeepSeek │  │ MiniMax  │  ...         │
│  └──────────┘  └──────────┘  └──────────┘             │
│  用户可自由添加任意 OpenAI 兼容 API Provider            │
└────────────────────────┬────────────────────────────────┘
                         │
                         ▼
┌─────────────────────────────────────────────────────────┐
│                 Call Logger (调用日志)                   │
│  - 原始输入 (raw_input)                                 │
│  - 原始输出 (raw_output)                                │
│  - Token 消耗 (prompt_tokens, completion_tokens)       │
│  - 时间戳 (timestamp)                                   │
│  - 模型信息 (model, provider)                           │
└─────────────────────────────────────────────────────────┘
```

---

## 4. 核心模块设计

### 4.1 Provider 架构（多模型支持）

**参考：** Chatbox 的 Registry 架构 + mo-agent 的 Provider 设计

**核心原则：** 用户可以自由添加任意 OpenAI 兼容 API，无需修改代码

#### Provider 注册流程

```
用户执行: novel-agent provider add <name> <api_key> <base_url> [options]

1. 验证 API 连通性 (发送一个 minimal 请求)
2. 写入配置文件: ~/.novel-agent/providers.yaml
3. 自动发现可用模型列表
4. 保存 Provider 配置
```

#### Provider 接口

```python
class BaseProvider(ABC):
    @abstractmethod
    def chat(self, messages: list, model: str, **kwargs) -> ChatResponse:
        """发送对话请求，返回 ChatResponse"""

    @abstractmethod
    def list_models(self) -> list[str]:
        """列出可用模型"""

    @abstractmethod
    def estimate_tokens(self, text: str) -> int:
        """估算 token 数量"""

class OpenAICompatibleProvider(BaseProvider):
    """所有 OpenAI 兼容 API 的基类"""
    def __init__(self, api_key: str, base_url: str, name: str = "custom"):
        self.api_key = api_key
        self.base_url = base_url.rstrip('/')
        self.name = name
        self._client = OpenAI(api_key=api_key, base_url=f"{base_url}/v1")

    def chat(self, messages: list, model: str, **kwargs) -> ChatResponse:
        # 调用逻辑
        # 记录原始输入/输出到日志
        return response

    def list_models(self) -> list[str]:
        # 调用 /models 端点获取模型列表
```

#### 内置 Provider

| Provider | Base URL | 备注 |
|----------|----------|------|
| openai | https://api.openai.com | 官方 OpenAI |
| deepseek | https://api.deepseek.com | DeepSeek 系列 |
| minimax | https://api.minimaxi.com | MiniMax 系列 |
| ollama | http://localhost:11434 | 本地 Ollama |

#### 用户自定义 Provider

```bash
# 添加自定义 Provider (OpenAI 兼容)
novel-agent provider add myprovider --api-key sk-xxx --base-url https://api.myprovider.com --models gpt-4,gpt-3.5

# 查看已注册的 Provider
novel-agent provider list

# 切换默认 Provider
novel-agent provider use myprovider

# 删除 Provider
novel-agent provider remove myprovider
```

### 4.2 新格式角色卡（目录形式）

**结构：** 每个角色一个目录，包含三个核心文件：
- `soul.yaml` — 角色灵魂设定（人格、性格、语言风格）
- `memory.md` — 角色记忆文件（动态累积）
- `relationships/` — 关系目录，里面是 `【其他角色名】.yaml` 文件

**判断标准（API 过滤用）：** 必须同时存在 `soul.yaml` + `memory.md` + `relationships/` 目录，才算符合新格式。

```
characters/
├── 萨阿黛/              # 角色目录（新格式）
│   ├── soul.yaml        # 角色灵魂设定
│   ├── memory.md        # 角色记忆
│   └── relationships/   # 关系目录
│       ├── 叶尔克.yaml  # 与其他角色的关系
│       └── 明远.yaml
├── 萨阿黛.yaml          # 旧格式（单个YAML，已废弃）
└── ...
```

#### soul.yaml — 角色灵魂

```yaml
# soul.yaml
name: 萨阿黛
role: 主角
age: 28
gender: 女

personality: |
  性格内向但内心坚定，重情重义。
  面对弱者有同情心，面对强者不卑不亢。

appearance: |
  身高一米六五，面容清秀，眉宇间有一股英气。
  身穿素色长裙，腰间挂着一枚玉佩。

background: |
  出身于偏远山村，父母早亡。
  从小被师父收养，学习医术。
  师父去世后，独自闯荡江湖。

speech_style: |
  善用短句，言简意赅。
  情绪激动时偶有长句。
  习惯用"..."表示沉默。

core_traits:
  - trait: 忠诚
    example: 对朋友赴汤蹈火，绝不背叛
  - trait: 固执
    example: 认准的事绝不回头
```

#### memory.md — 角色记忆

```markdown
# 萨阿黛-memory.md

<memory id="001" date="2026-05-05" chapter="第3章">
## 提取的记忆

- 与叶尔克在酒馆第一次相遇，对他的第一印象是"眼神锐利"
- 叶尔克手腕上有伤疤，来源不明
- 叶尔克主动搭话，提到"北方的雪已经化了"
</memory>

<memory id="002" date="2026-05-06" chapter="第4章">
## 提取的记忆

- 在城门口再次遇到叶尔克，他似乎在躲避什么人
- 帮助叶尔克甩开了跟踪者
- 叶尔克透露自己的真名是"耶尔凯"
</memory>
```

#### relationships/【角色名】.yaml — 角色关系

```yaml
# relationships/叶尔克.yaml
character: 叶尔克
relationship_type: 友人
strength: 40
history: |
  在酒馆偶然相识，当时他在躲避什么人。
  帮助他甩开跟踪者后，他透露了真名。
notes: ""
```

### 4.3 旧格式（已废弃）

旧格式是单个 `角色名.yaml` 文件，包含所有信息（soul、memory、relationships 混在一起）。**不再支持**，API 会自动过滤。

**参考：** CharMemory (SillyTavern 扩展) 的提取 + 存储分离架构

#### 记忆存储格式

```markdown
# 角色名-memories.md

<memory id="001" date="2026-05-05" chapter="第3章">
## 提取的记忆

- 角色A和角色B在酒馆第一次相遇，角色A对角色B第一印象是"眼神锐利"
- 角色A注意到角色B手腕上有伤疤，来源不明
- 角色B主动搭话，提到"北方的雪已经化了"

</memory>

<memory id="002" date="2026-05-06" chapter="第4章">
## 提取的记忆

- 角色A和角色B在城门口再次相遇，角色B似乎在躲避什么人
- 角色A帮助角色B甩开了跟踪者
- 角色B告诉角色A自己的真名是"XXX"

</memory>
```

#### 记忆提取流程

```
1. 章节写作完成
2. 触发记忆提取 (LLM 分析)
   - 输入: 角色卡 + 章节内容 + 当前记忆
   - 输出: <memory> 格式的记忆块
3. 追加到角色记忆文件
4. (可选) 向量存储用于检索
```

#### 记忆检索流程

```
1. 写作新章节前
2. 构建检索查询:
   - 当前章节概述
   - 角色当前位置/状态
   - 相关角色
3. 语义检索记忆库
4. 召回 Top-K 相关记忆
5. 注入到 System Prompt
```

### 4.4 世界状态系统

```yaml
# 世界状态: world-state.yaml
meta:
  title: "小说标题"
  genre: "玄幻/都市/科幻"
  timeline: "主线时间线"
  current_time: "当前故事时间点"

# 场景管理
scenes:
  - id: scene_001
    name: "场景名称"
    location: "地点"
    description: "场景描述"
    characters: ["角色1", "角色2"]
    status: "活跃/已离开/废弃"

# 事件记录（按时间线）
events:
  - id: event_001
    date: "故事内时间"
    chapter: "章节"
    title: "事件标题"
    description: "事件描述"
    participants: ["角色1", "角色2"]
    consequences: "后续影响"

# 关系网络（动态）
relationships:
  - from: "角色A"
    to: "角色B"
    type: "关系类型"
    strength: 0-100  # 关系强度
    history:
      - event: "关系变化事件"
        chapter: "发生章节"
```

### 4.5 调用日志系统

**核心要求：** 每次 LLM 调用都要完整记录

#### 日志文件格式

```json
// logs/calls/call_2026-05-05_143022_abc123.json
{
  "id": "call_2026-05-05_143022_abc123",
  "timestamp": "2026-05-05T14:30:22.123Z",
  "provider": "deepseek",
  "model": "deepseek-chat",
  
  "request": {
    "raw": {
      "model": "deepseek-chat",
      "messages": [
        {"role": "system", "content": "..."},
        {"role": "user", "content": "..."}
      ],
      "temperature": 0.7,
      "max_tokens": 2000
    },
    "estimated_prompt_tokens": 1234
  },
  
  "response": {
    "raw": {
      "id": "...",
      "choices": [{"message": {"content": "..."}}],
      "usage": {
        "prompt_tokens": 1234,
        "completion_tokens": 567,
        "total_tokens": 1801
      }
    }
  },
  
  "tokens": {
    "prompt_tokens": 1234,
    "completion_tokens": 567,
    "total_tokens": 1801
  },
  
  "latency_ms": 2345,
  "status": "success",
  "error": null
}
```

#### 日志查询命令

```bash
# 查看最近调用
novel-agent logs --recent 10

# 查看指定章节的调用
novel-agent logs --chapter "第3章"

# 统计 Token 消耗
novel-agent logs --stats --from 2026-05-01 --to 2026-05-05

# 导出调用记录
novel-agent logs --export --format json --output calls.json
```

---

## 5. 命令行接口设计

### 5.1 主命令结构

```
novel-agent <command> [options]

Commands:
  chapter      章节管理
    new           创建新章节
    write         写章节
    list          列出章节
    status        章节状态
    
  character     角色管理
    new           创建角色
    list          列出角色
    update        更新角色
    memory        查看/编辑角色记忆
    
  world          世界状态
    init          初始化世界
    state         查看/更新世界状态
    scene         管理场景
    
  provider       模型提供商
    list          列出已注册的 Provider
    add           添加新 Provider
    remove        删除 Provider
    use           设置默认 Provider
    test          测试 Provider 连接
    
  logs           调用日志
    list          查看调用记录
    stats         统计 Token 消耗
    export        导出日志
    
  session        会话管理
    new           创建新会话
    resume        继续会话
    list          列出会话
```

### 5.2 章节写作流程

```bash
# 1. 创建新章节
novel-agent chapter new --title "第3章：初入江湖" --overview "主角离开村庄，来到第一座城池..."

# 2. 开始写章节
novel-agent chapter write --chapter "第3章" --input-type outline
# 输入: 本章概述内容...

# 3. 系统自动:
#    - 加载角色卡和记忆
#    - 加载世界状态
#    - 构建上下文
#    - 调用 LLM 生成
#    - 更新角色记忆
#    - 更新世界状态
#    - 记录调用日志

# 4. 查看状态
novel-agent chapter status --chapter "第3章"
```

---

## 6. 技术选型

| 组件 | 技术选型 | 理由 |
|------|----------|------|
| **核心语言** | Python 3.11+ | 生态丰富，快速开发 |
| **CLI 框架** | Click | 轻量级命令行框架 |
| **配置存储** | YAML | 人类可读，易于编辑 |
| **日志存储** | JSON Lines | 便于追加和查询 |
| **向量存储** | SQLite FTS5 | 轻量级，无需额外服务 |
| **API 调用** | httpx | 异步 HTTP 客户端 |
| **LLM SDK** | OpenAI SDK | 兼容性好 |
| **依赖注入** | dataclasses | 轻量级，不需要框架 |

---

## 7. 项目结构

```
novel-agent/
├── SPEC.md
├── README.md
├── pyproject.toml
├── src/
│   └── novel_agent/
│       ├── __init__.py
│       ├── __main__.py           # 入口点
│       ├── cli.py                # CLI 命令定义
│       ├── config.py             # 配置管理
│       ├── models/
│       │   ├── __init__.py
│       │   ├── provider.py       # Provider 基类
│       │   ├── openai_.py        # OpenAI Provider
│       │   ├── deepseek.py       # DeepSeek Provider
│       │   ├── minimax.py        # MiniMax Provider
│       │   └── ollama.py          # Ollama Provider
│       ├── memory/
│       │   ├── __init__.py
│       │   ├── character.py      # 角色管理
│       │   ├── extractor.py      # 记忆提取
│       │   └── retriever.py      # 记忆检索
│       ├── world/
│       │   ├── __init__.py
│       │   ├── state.py          # 世界状态
│       │   └── events.py         # 事件管理
│       ├── context/
│       │   ├── __init__.py
│       │   ├── builder.py        # 上下文构建
│       │   └── engine.py          # 上下文引擎
│       ├── chapter/
│       │   ├── __init__.py
│       │   ├── manager.py        # 章节管理
│       │   └── writer.py         # 写作引擎
│       ├── logs/
│       │   ├── __init__.py
│       │   ├── logger.py         # 调用日志
│       │   └── stats.py          # 统计查询
│       └── utils/
│           ├── __init__.py
│           └── token.py          # Token 估算
├── data/
│   └── projects/                 # 项目数据目录
│       └── demo_project/
│           ├── config.yaml
│           ├── characters/
│           │   └── character.yaml
│           ├── memories/
│           │   └── character-memories.md
│           ├── world/
│           │   └── world-state.yaml
│           ├── chapters/
│           │   ├── chapter_001.md
│           │   └── chapter_002.md
│           └── logs/
│               └── calls/
├── tests/
│   ├── test_provider.py
│   ├── test_memory.py
│   └── test_chapter.py
└── docs/
    ├── getting-started.md
    ├── provider-guide.md
    └── memory-guide.md
```

---

## 8. 开发计划

### Phase 1: 核心框架 (MVP)

- [ ] 项目脚手架搭建
- [ ] Provider 架构实现（支持 OpenAI 兼容 API）
- [ ] 基础 CLI 命令
- [ ] 调用日志记录
- [ ] 角色卡读写

### Phase 2: 记忆系统

- [ ] 角色记忆提取
- [ ] 角色记忆检索
- [ ] 世界状态管理
- [ ] 上下文构建引擎

### Phase 3: 章节写作

- [ ] 章节管理命令
- [ ] 写作流程整合
- [ ] 自动记忆更新
- [ ] 多模型支持

### Phase 4: 增强功能

- [ ] 向量存储检索
- [ ] Web UI
- [ ] 多角色剧情引擎
- [ ] 插件系统

---

## 9. 参考资料

- [Chatbox Provider 架构](./reference/chatbox-provider.md)
- [CharMemory 记忆系统](./reference/charmemory-architecture.md)
- [SillyTavern 角色卡格式](./reference/sillytavern-cards.md)
- [ai-agent-development Skill](./reference/ai-agent-scaffold.md)

---

## 10. 附录

### A. Provider 定义文件格式 (providers.yaml)

```yaml
providers:
  myprovider:
    name: "My Custom Provider"
    api_key: "sk-xxx"
    base_url: "https://api.myprovider.com"
    models:
      - model_id: "gpt-4"
        context_window: 128000
        max_output: 4096
      - model_id: "gpt-3.5"
        context_window: 16385
        max_output: 4096
    enabled: true
    
  deepseek:
    # 内置 Provider 配置
    enabled: true
    api_key: "${DEEPSEEK_API_KEY}"  # 支持环境变量
```

### B. Token 消耗统计输出示例

```
$ novel-agent logs --stats --from 2026-05-01 --to 2026-05-05

📊 Token 消耗统计 (2026-05-01 ~ 2026-05-05)
═══════════════════════════════════════

总调用次数:     45 次
总 Prompt:      125,678 tokens
总 Completion:   34,567 tokens
总消耗:         160,245 tokens

按 Provider 分布:
  deepseek:     98,234 tokens (61.3%)
  openai:       45,678 tokens (28.5%)
  minimax:      16,333 tokens (10.2%)

按章节分布:
  第1章:        45,234 tokens
  第2章:        56,789 tokens
  第3章:        58,222 tokens
```
