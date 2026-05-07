# SillyTavern 角色卡格式参考

## 来源

`E:\roleplay_projects\SillyTavern\` (SillyTavern 本身)
`E:\roleplay_projects\sillytavern-character-memory\` (CharMemory 扩展)

## SillyTavern 角色卡

SillyTavern 使用 JSON 格式存储角色信息，通常包含：
- `name` - 角色名称
- `description` - 角色描述 (会注入到 System Prompt)
- `avatar` - 头像文件名
- `chats` - 聊天记录目录
- `flags` - 角色标志
- `extensions` - 扩展数据

## SillyTavern 角色卡示例 (部分)

```json
{
  "name": "Seraphina",
  "description": "A mysterious woman with silver hair...",
  "avatar": "seraphina.png",
  "notes": "Player's first contact in the story",
  "character_version": "1.0",
  "extensions": {
    "sprite": {...},
    "voice": {...}
  }
}
```

## CharMemory 使用的角色卡

CharMemory 在提取记忆时，会将角色卡内容作为上下文发送给 LLM：

```javascript
const extractionPrompt = `
${charName} 的角色卡:
${charCard}

已有记忆:
${existingMemories}

近期对话:
${recentMessages}
...
`
```

## 改造方向

我们项目的角色卡格式（YAML）需要包含：

### 必须字段

```yaml
name: "角色名称"
role: "主角/配角/反派"

base:
  age: 25
  gender: "男/女/其他"
  appearance: "外貌描述"
  personality: "性格描述"
  background: "背景故事"

speech:
  style: "正式/随意/文艺/口语"
  vocabulary: "词汇特点"
  sentence_patterns: "句式特点"

relationships:
  - target: "其他角色"
    type: "关系类型"
    status: "关系状态"

core_traits:
  - trait: "核心特质"
    example: "典型表现"
```

### 动态字段 (每次写作后更新)

```yaml
state:
  location: "当前位置"
  mood: "当前情绪"
  goal: "当前目标"

recent_events:
  - "近期事件"
```
