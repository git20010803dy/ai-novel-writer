# CharMemory 架构参考

## 来源

`E:\roleplay_projects\sillytavern-character-memory\`

## 核心设计

CharMemory 是一个 SillyTavern 扩展，自动从对话中提取角色记忆。

### 核心组件

| 组件 | 文件 | 职责 |
|------|------|------|
| 主模块 | `index.js` | 事件监听、提取流程、UI 控制器 |
| 工具库 | `lib.js` | 纯函数：解析、格式化、序列化 |
| 编辑器 | `editor.js` | 记忆块编辑器 |
| 设置页 | `settings.html` | 侧边栏 UI |

### 提取流程

```
1. 监听 CHARACTER_MESSAGE_RENDERED 事件
2. 每 N 条消息 (可配置) 触发一次提取
3. 收集未处理的消息块
4. 剥离非叙事内容 (代码块、HTML 标签)
5. 发送已有记忆 + 最近消息 + 角色卡 到 LLM
6. 解析 <memory> 标签块
7. 追加到角色 Data Bank 文件
8. Vector Storage 自动处理向量化和检索
```

### 记忆格式

```markdown
<memory chat="main_chat_abc123" date="2024-01-15 14:30">
- Bullet point 格式的记忆
- 每个提取周期一个块
</memory>
```

### 提取 Prompt 模板

```markdown
{{charName}} 的角色卡:
{{charCard}}

已有记忆:
{{existingMemories}}

近期对话:
{{recentMessages}}

请从对话中提取与 {{charName}} 相关的新记忆...
以 <memory> 格式输出。
```

### Provider 系统

支持三种提取源：
- `MAIN_LLM` - 使用主对话的 LLM
- `WEBLLM` - 使用浏览器端 WebLLM
- `PROVIDER` - 使用独立的 API Provider

### 向量存储

使用 SillyTavern 内置的 Vector Storage，自动：
1. 将记忆文件转为向量
2. 根据当前对话检索相关记忆
3. 在生成时注入相关记忆

## 关键文件

| 文件 | 作用 |
|------|------|
| `index.js` | 主逻辑：事件监听、提取、UI |
| `lib.js` | 纯函数工具库 |
| `editor.js` | 记忆编辑器工厂 |
| `settings.html` | 侧边栏 UI 模板 |
| `manifest.json` | 扩展清单 |

## 重要常量

```javascript
const MODULE_NAME = 'charMemory'
const DEFAULT_FILE_NAME = 'char-memories.md'
const MAX_LOG_ENTRIES = 500
```

## 重要函数

```javascript
// 解析记忆
parseMemories(text) -> MemoryBlock[]

// 合并记忆块
mergeMemoryBlocks(blocks) -> MemoryBlock[]

// 格式化对话消息
formatChatMessages(messages, format) -> string

// 替换 Prompt 模板
substitutePromptTemplate(template, variables) -> string
```
