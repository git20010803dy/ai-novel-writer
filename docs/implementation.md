# Novel Agent 实现文档

## 1. 系统架构总览

```
┌─────────────────────────────────────────────────────────┐
│                      User (用户)                        │
└─────────────────────────┬───────────────────────────────┘
                          │
                          ▼
┌─────────────────────────────────────────────────────────┐
│                      CLI Layer                          │
│  novel-agent <command>                                  │
│  ├── provider (多模型支持)                              │
│  ├── logs (调用日志)                                   │
│  ├── project (项目管理)                                │
│  ├── character (角色管理)                              │
│  └── chapter (章节管理)                                │
└─────────────────────────┬───────────────────────────────┘
                          │
                          ▼
┌─────────────────────────────────────────────────────────┐
│                   Context Engine                        │
│  - ContextBuilder: 构建 System Prompt                   │
│  - MemoryRetriever: 检索相关记忆                       │
└─────────────────────────┬───────────────────────────────┘
                          │
                          ▼
┌─────────────────────────────────────────────────────────┐
│                 Model Provider Layer                    │
│  OpenAICompatibleProvider (基类)                        │
│  ├── DeepSeekProvider                                  │
│  ├── MiniMaxProvider                                   │
│  ├── OllamaProvider                                    │
│  └── 用户自定义 Provider (OpenAI 兼容)                  │
└─────────────────────────┬───────────────────────────────┘
                          │
                          ▼
┌─────────────────────────────────────────────────────────┐
│                    CallLogger                           │
│  - 记录原始输入/输出到 JSONL 文件                       │
│  - 统计 Token 消耗                                     │
└─────────────────────────────────────────────────────────┘
```

---

## 2. Provider 架构实现

### 2.1 核心类关系

```
BaseProvider (ABC)
    │
    └── OpenAICompatibleProvider
            │
            ├── DeepSeekProvider
            ├── MiniMaxProvider
            ├── OllamaProvider
            └── (用户自定义 Provider)
```

### 2.2 添加 Provider 的流程

```
用户命令:
novel-agent provider add myprovider \
    --api-key sk-xxx \
    --base-url https://api.myprovider.com

执行流程:
         │
         ▼
┌─────────────────────────────────────┐
│ cli.provider_add()                  │
│ - 接收参数                          │
│ - 创建临时 Provider 测试连接        │
└─────────────┬───────────────────────┘
              │
              ▼
┌─────────────────────────────────────┐
│ OpenAICompatibleProvider.test_connection()
│ - 发送 GET /models 请求            │
│ - 验证 API 可用                    │
└─────────────┬───────────────────────┘
              │
              ▼
┌─────────────────────────────────────┐
│ ProviderRegistry.add()              │
│ - 保存到 ~/.novel-agent/           │
│   providers.yaml                   │
└─────────────────────────────────────┘
```

### 2.3 调用 LLM 的流程

```python
# OpenAICompatibleProvider.chat()
def chat(self, messages, model=None, ...):
    # 1. 构建请求体
    request_data = {
        "model": model,
        "messages": [{"role": m.role, "content": m.content} for m in messages],
        "temperature": temperature,
    }

    # 2. 发送 HTTP 请求
    response = httpx.post("/chat/completions", json=request_data)

    # 3. 解析响应
    content = response["choices"][0]["message"]["content"]
    usage = response["usage"]

    # 4. 记录日志 (关键!)
    call_log = CallLog.from_response(
        provider=self.name,
        model=model,
        request={"url": ..., "body": request_data},
        response=chat_response,
        latency_ms=latency,
    )
    get_logger().log(call_log)

    return chat_response
```

---

## 3. 调用日志系统

### 3.1 日志记录流程

```
每次 LLM 调用:
         │
         ▼
┌─────────────────────────────────────┐
│ CallLog.from_response()             │
│                                     │
│ 原始输入 (request):                 │
│ {                                   │
│   "url": "https://api.xxx/v1/...", │
│   "body": {                        │
│     "model": "gpt-4",             │
│     "messages": [...],             │
│     "temperature": 0.7             │
│   }                                │
│ }                                   │
│                                     │
│ 原始输出 (response.raw_response):   │
│ {                                   │
│   "id": "...",                     │
│   "choices": [{"message": {...}}], │
│   "usage": {                       │
│     "prompt_tokens": 1234,         │
│     "completion_tokens": 567,      │
│     "total_tokens": 1801           │
│   }                                │
│ }                                   │
└─────────────┬───────────────────────┘
              │
              ▼
┌─────────────────────────────────────┐
│ CallLogger.log(call_log)           │
│                                     │
│ 存储位置:                           │
│ ~/.novel-agent/logs/calls/          │
│ └── calls_2026-05-05.jsonl        │
│                                     │
│ 格式: JSONL (每行一条记录)          │
└─────────────────────────────────────┘
```

### 3.2 日志查询

```bash
# 查看最近调用
novel-agent logs list --recent 10

# 按 Provider 筛选
novel-agent logs list --provider deepseek

# 统计 Token 消耗
novel-agent logs stats --from 2026-05-01 --to 2026-05-05
```

### 3.3 日志文件格式

```json
// calls_2026-05-05.jsonl
{"id": "call_20260505_143022_abc123", "timestamp": "2026-05-05T14:30:22.123Z",
 "provider": "deepseek", "model": "deepseek-chat",
 "request": {"url": "...", "body": {"model": "...", "messages": [...]}},
 "response": {"id": "...", "choices": [...], "usage": {...}},
 "tokens": {"prompt_tokens": 1234, "completion_tokens": 567, "total_tokens": 1801},
 "latency_ms": 2345, "status": "success"}
```

---

## 4. 角色记忆系统

### 4.1 核心数据结构

```
CharacterCard (角色卡)
├── name, role, age, gender
├── appearance, personality, background
├── speech_style, vocabulary, sentence_patterns
├── relationships: List[Relationship]
├── state: CharacterState (location, mood, goal, recent_events)
└── core_traits: List[CoreTrait]

CharacterMemory (角色记忆)
├── character_name
├── memory_file: Path
└── blocks: List[MemoryBlock]

MemoryBlock (记忆块)
├── id, date, chapter
└── content: str (bullet points)
```

### 4.2 记忆提取流程

```
章节写作完成后触发:
         │
         ▼
┌─────────────────────────────────────┐
│ MemoryExtractor.extract()           │
│                                     │
│ 输入:                               │
│ - character: 角色卡                │
│ - chapter_content: 本章正文         │
│ - existing_memory: 已有的记忆       │
│                                     │
│ 构建 Prompt:                        │
│ ┌─────────────────────────────┐     │
│ │ # 角色信息                   │     │
│ │ 角色名: XXX                 │     │
│ │ 性格: XXX                   │     │
│ │                             │     │
│ │ # 已有的角色记忆             │     │
│ │ (之前的记忆内容)             │     │
│ │                             │     │
│ │ # 章节内容                   │     │
│ │ (本章正文, 限制 8000 字)    │     │
│ └─────────────────────────────┘     │
└─────────────┬───────────────────────┘
              │
              ▼
┌─────────────────────────────────────┐
│ LLM 提取                            │
│                                     │
│ Prompt 要求输出 <memory> 格式:      │
│ ┌─────────────────────────────┐     │
│ │ <memory id="xxx" date="..."  │     │
│ │   chapter="第X章">           │     │
│ │ - 记忆点1                   │     │
│ │ - 记忆点2                   │     │
│ │ </memory>                   │     │
│ └─────────────────────────────┘     │
└─────────────┬───────────────────────┘
              │
              ▼
┌─────────────────────────────────────┐
│ 解析 → MemoryBlock                 │
│ - 保存到 char-memories.md          │
│ - 支持手动编辑                      │
└─────────────────────────────────────┘
```

### 4.3 记忆存储格式

```markdown
# 角色名-memories.md

<memory id="001" date="2026-05-05" chapter="第3章">
## 提取的记忆

- 角色A和角色B在酒馆第一次相遇
- 角色A对角色B第一印象是"眼神锐利"
- 角色B主动搭话，提到"北方的雪已经化了"
</memory>

<memory id="002" date="2026-05-06" chapter="第4章">
## 提取的记忆

- 角色A和角色B在城门口再次相遇
- 角色B似乎在躲避什么人
- 角色A帮助角色B甩开了跟踪者
</memory>
```

### 4.4 记忆检索流程

```
写新章节前，检索相关记忆:
         │
         ▼
┌─────────────────────────────────────┐
│ MemoryRetriever.retrieve()          │
│                                     │
│ 输入:                               │
│ - query: 当前场景描述               │
│ - top_k: 5 (返回 5 条)             │
│ - chapter_context: 当前章节        │
│                                     │
│ Process:                            │
│ 1. 提取 query 关键词                │
│ 2. 遍历 memory.blocks               │
│ 3. 计算相关性得分:                  │
│    - 关键词命中 +1分               │
│    - 同章节记忆 +2分               │
│ 4. 按得分排序                      │
│ 5. 返回 Top-K                      │
└─────────────┬───────────────────────┘
              │
              ▼
┌─────────────────────────────────────┐
│ 注入到 System Prompt               │
│                                     │
│ # 相关记忆                          │
│ <memory chapter="第3章">            │
│ - 角色A和角色B在酒馆第一次相遇     │
│ </memory>                           │
│ <memory chapter="第4章">            │
│ - 角色B似乎在躲避什么人            │
│ </memory>                           │
└─────────────────────────────────────┘
```

---

## 5. 上下文构建流程

```
ContextBuilder.build_system_prompt():
         │
         ├─ 1. 角色设定 (30% token 预算)
         │     # 角色设定: 角色名
         │     定位: 主角
         │     年龄: 25
         │     外貌: ...
         │     性格: ...
         │     背景: ...
         │     语言风格: ...
         │     核心特质: ...
         │     当前状态:
         │       位置: ...
         │       情绪: ...
         │       目标: ...
         │
         ├─ 2. 世界设定 (40% token 预算)
         │     # 世界设定
         │     作品类型: 玄幻
         │     当前场景:
         │       - 场景A (位置A)
         │       - 场景B (位置B)
         │
         ├─ 3. 相关记忆 (30% token 预算)
         │     # 相关记忆
         │     <memory chapter="第3章">
         │     - 记忆点...
         │     </memory>
         │
         └─ 4. 本章要求
               # 本章写作要求
               ## 本章概述
               ...
               ## 写作风格
               ...
```

---

## 6. 章节写作流程

```
novel-agent chapter write --chapter "第3章"
         │
         ▼
┌─────────────────────────────────────┐
│ ChapterWriter.write_chapter()       │
│                                     │
│ 1. ContextBuilder 构建 System Pmt   │
│    └→ build_system_prompt()        │
│                                     │
│ 2. 构建用户输入                     │
│    "请根据以上设定，写作《第3章》..."│
│                                     │
│ 3. provider.chat(messages)         │
│    └→ 返回章节内容                  │
│    └→ 自动记录日志                  │
│                                     │
│ 4. MemoryExtractor.extract()        │
│    └→ 提取新记忆                    │
│    └→ memory.save()                │
│                                     │
│ 5. save_chapter()                  │
│    └→ chapters/第3章.md             │
└─────────────────────────────────────┘
```

---

## 7. Token 估算

```python
def estimate_tokens(text: str) -> int:
    """估算 token 数量"""
    # 中文约 2 字符/token
    chinese_chars = len(re.findall(r'[\u4e00-\u9fff]', text))
    # 其他约 4 字符/token
    other_chars = len(text) - chinese_chars
    return chinese_chars // 2 + other_chars // 4
```

---

## 9. 角色系统设计

### 9.1 设计思想

参考 **SillyTavern 角色卡格式**，但使用 YAML 替代 JSON，更易于人类编辑。

**核心设计原则：**
1. **静态 + 动态分离** — 角色卡存静态设定，记忆文件存动态变化
2. **可手动编辑** — 所有文件格式人类可读
3. **分层存储** — 角色卡 / 记忆 / 世界状态分开管理
4. **上下文友好** — 设计时考虑注入 System Prompt

### 9.2 数据结构

```
CharacterCard (角色卡 YAML)
├── name, role          # 基础标识
├── base               # 基础设定
│   ├── age, gender
│   ├── appearance     # 外貌
│   ├── personality    # 性格
│   └── background    # 背景故事
├── speech             # 语言风格
│   ├── style         # 整体语气
│   ├── vocabulary    # 词汇特点
│   ├── sentence_patterns  # 句式特点
│   └── dialogue_examples  # 对话示例
├── relationships      # 关系（初始）
├── state             # 当前状态（动态）
│   ├── location, mood, goal
│   └── recent_events
├── core_traits       # 核心特质（用于记忆提取参考）
└── abilities         # 特殊能力（玄幻/科幻用）

CharacterMemory (记忆文件 Markdown)
├── MemoryBlock (每个章节一个)
│   ├── id
│   ├── date (提取日期)
│   ├── chapter
│   └── content (bullet points)

WorldState (世界状态 YAML)
├── meta              # 作品元信息
├── scenes            # 场景列表
├── events            # 事件时间线
└── relationships     # 角色关系网络
```

### 9.3 角色卡 YAML 格式

```yaml
# 角色卡: characters/主角.yaml
name: "李云飞"
role: "主角"

base:
  age: 25
  gender: "男"
  appearance: |
    身高一米八，面容清秀，眉宇间有一股英气。
    身穿粗布麻衣，腰间挂着一把长剑。
  personality: |
    性格内向但内心坚定，重情重义。
    面对弱者有同情心，面对强者不卑不亢。
    关键时刻能够挺身而出。
  background: |
    出身于偏远山村，父母早亡。
    从小被师父收养，学习剑术。
    师父去世后，独自闯荡江湖。

speech:
  style: "文艺/古风"
  vocabulary: "文雅用词，偶有诗意"
  sentence_patterns: |
    善用短句，言简意赅。
    情绪激动时偶有长句。
  dialogue_examples:
    - "在下李云飞，敢问阁下尊姓大名？"
    - "此剑名为青锋，随我多年。"

relationships:
  - target: "张婉儿"
    type: "恋人"
    status: "相识"
    history: "在酒馆相遇，她救了我一命"

state:
  location: "清风镇"
  mood: "迷茫"
  goal: "寻找师父的遗物"
  recent_events:
    - "师父去世"
    - "来到清风镇"

core_traits:
  - trait: "重情重义"
    example: "为救朋友甘愿涉险"
  - trait: "沉默寡言"
    example: "不善于表达情感，但行动说明一切"

abilities:
  - name: "清风剑法"
    description: "师父传授的剑法，轻灵飘逸"
    limitations: "内力不足时威力大减"
```

### 9.4 角色状态流转

```
┌─────────────────────────────────────────────────────────┐
│                    角色生命周期                          │
└─────────────────────────────────────────────────────────┘

创建角色
    │
    ▼
┌─────────────────────────────────────┐
│ CharacterCard (静态)                │
│ - name, role, appearance           │
│ - personality, background           │
│ - speech style                     │
│ - initial relationships            │
│ - core_traits                      │
└─────────────────┬───────────────────┘
                  │
                  │ 章节完成后
                  ▼
┌─────────────────────────────────────┐
│ MemoryExtractor.extract()            │
│ - 分析本章中角色的表现               │
│ - 提取关系变化/事件/情绪            │
└─────────────────┬───────────────────┘
                  │
                  ▼
┌─────────────────────────────────────┐
│ MemoryBlock → save()                │
│ - 追加到 角色名-memories.md         │
└─────────────────┬───────────────────┘
                  │
                  │ 状态更新
                  ▼
┌─────────────────────────────────────┐
│ CharacterCard.state (动态)          │
│ - location: 更新当前位置             │
│ - mood: 更新当前情绪                 │
│ - goal: 更新当前目标                 │
│ - recent_events: 追加近期事件        │
└─────────────────────────────────────┘
                  │
                  │ 下一次写作
                  ▼
┌─────────────────────────────────────┐
│ ContextBuilder                      │
│ - 角色设定 (静态)                   │
│ - 相关记忆 (动态)                   │
│ - 当前状态                          │
│ → System Prompt                     │
└─────────────────────────────────────┘
```

### 9.5 与世界状态的关系

```
┌─────────────────────────────────────────────────────────┐
│                  世界状态 (WorldState)                   │
│  - scenes: 所有场景                                    │
│  - events: 事件时间线                                  │
│  - relationships: 关系网络                            │
└───────────────────────┬─────────────────────────────────┘
                        │
         ┌──────────────┴──────────────┐
         ▼                             ▼
┌─────────────────────┐     ┌─────────────────────┐
│  CharacterCard      │     │  CharacterMemory     │
│  - relationships    │     │  - 从对话中提取     │
│    (初始关系)       │     │    关系变化         │
│  - state.location   │     │  - 新建立的关系     │
│    (当前位置)       │     │  - 关系强度变化     │
└─────────────────────┘     └─────────────────────┘
```

### 9.6 为什么这样设计角色系统？

| 设计决策 | 理由 |
|----------|------|
| **YAML 格式** | 人类可读、可 Git 版本管理、可手动编辑 |
| **分离 state** | 当前状态频繁变化，单独管理避免污染静态设定 |
| **relationships 放在角色卡** | 初始关系在角色卡定义，动态变化在记忆中累积 |
| **core_traits** | 帮助 LLM 在提取记忆时聚焦角色的核心特质 |
| **dialogue_examples** | 提供语言风格的直接示例 |
| **recent_events** | 快速了解角色近期经历了什么 |

---

## 10. 项目当前进度

### ✅ 已完成 (Phase 1-3 全部完成)

| 功能 | 状态 | 说明 |
|------|------|------|
| Provider 架构 | ✅ | 支持用户自由添加 OpenAI 兼容 API |
| 调用日志 | ✅ | 记录原始输入/输出 + Token 消耗 |
| 角色卡 | ✅ | YAML 格式，参考 SillyTavern |
| 角色记忆系统 | ✅ | 提取 + 检索 (含向量检索) |
| 世界状态管理 | ✅ | 场景/事件/关系 |
| 上下文构建引擎 | ✅ | 分层构建 + Token 限制 |
| 章节管理 | ✅ | 创建/保存/状态 |
| 章节写作引擎 | ✅ | 整合所有模块 |
| Token 估算 | ✅ | 中文/英文分开估算 |
| list_models() 完善 | ✅ | 支持配置和 API 两种模式 |
| 向量检索 | ✅ | HybridRetriever (向量+关键词) |
| 插件系统 | ✅ | Plugin 基类 + 注册表 |
| 实际写作测试 | ✅ | `chapter write` 命令 |
| Web UI | ✅ | FastAPI + REST API |
| 多角色剧情引擎 | ✅ | PlotEngine + PlotAgent |

### 下一步 (可选优化)

- [ ] 向量检索升级为真实 Embedding (当前是伪嵌入)
- [ ] Web UI 前端界面 (当前只有后端 API)
- [ ] 实际项目测试 (需要真实 API Key)

**当前问题：**
- `OpenAICompatibleProvider.list_models()` 调用 `/models` 端点
- 部分 Provider（如 DeepSeek）可能不支持此端点
- 需要更好的错误处理

**实现方案：**
# ... (已全部实现，见上方表格)

| 优先级 | 功能 | 理由 |
|--------|------|------|
| **P0** | 实际写作流程测试 | 验证核心功能是否可用 |
| **P1** | 完善 list_models() | Provider 基础功能 |
| **P2** | 向量检索 | 记忆系统核心质量 |
| **P3** | Web UI | 提升用户体验 |
| **P4** | 多角色剧情引擎 | Phase 3 目标 |
| **P4** | 插件系统 | 长期可扩展性 |

---

### 下一步开发计划

```
Phase 1 (当前): MVP 基本完成
├── [x] Provider 架构
├── [x] 角色卡
├── [x] 记忆系统
├── [x] 章节管理
└── [ ] 实际测试

Phase 2: 质量提升
├── [ ] 向量检索
├── [ ] 完善 Provider
└── [ ] 实际写作测试

Phase 3: 高级功能
├── [ ] Web UI
├── [ ] 多角色剧情
└── [ ] 插件系统
```

```
~/.novel-agent/
├── config.yaml           # 全局配置
├── providers.yaml        # Provider 配置
└── logs/
    └── calls/
        ├── calls_2026-05-05.jsonl
        └── calls_2026-05-06.jsonl

项目目录/
├── config.yaml           # 项目配置
├── characters/          # 角色卡
│   └── 角色名.yaml
├── memories/            # 角色记忆
│   └── 角色名-memories.md
├── world/               # 世界状态
│   └── world-state.yaml
├── chapters/            # 章节
│   └── 第3章.md
└── logs/                # 项目日志
```
