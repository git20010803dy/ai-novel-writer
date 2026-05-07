# 快速入门

## 安装

```bash
cd /mnt/e/works_wsl2_hermes/novel-agent
pip install -e . --break-system-packages
```

验证安装：
```bash
novel-agent --version
```

## 1. 添加模型 Provider

```bash
# DeepSeek
novel-agent provider add deepseek \
  --api-key sk-xxx \
  --base-url https://api.deepseek.com \
  --default-model deepseek-chat

# MiniMax
novel-agent provider add minimax \
  --api-key xxx \
  --base-url https://api.minimax.chat/v1 \
  --default-model MiniMax-Text-01

# Ollama (本地)
novel-agent provider add ollama \
  --base-url http://localhost:11434/v1 \
  --default-model llama3
```

测试连接：
```bash
novel-agent provider test deepseek
```

## 2. 创建项目

```bash
novel-agent project new my-novel
cd my-novel
```

项目结构会自动创建：
```
my-novel/
├── config.yaml
├── characters/
├── chapters/
└── memories/
```

## 3. 创建角色

```bash
novel-agent character new --name "李云飞" --role "主角" --project my-novel
```

然后编辑 `characters/李云飞.yaml`，补充角色设定：

```yaml
name: 李云飞
role: 主角
personality: 坚韧不拔，沉默寡言
background: 出身农家，意外获得武功秘籍
appearance: 高大健壮，面容刚毅
speech:
  style: 简洁有力
  quirks: 常用短句
core_traits:
  - trait: 忠诚
    example: 对朋友赴汤蹈火
  - trait: 固执
    example: 认准的事绝不回头
relationships: []
state:
  location: 村庄
  mood: 平静
  goal: 找到武功秘籍的真相
```

## 4. 开始写作

```bash
novel-agent chapter new -p my-novel -c "第1章 意外发现"
```

编辑章节元数据 `chapters/第1章/meta.yaml`：
```yaml
title: 第1章 意外发现
summary: 李云飞在山中采药时意外发现了一本泛黄的古书...
characters:
  - 李云飞
status: draft
```

开始写作：
```bash
novel-agent chapter write -p my-novel -c "第1章" --character "李云飞"
```

输入本章概述后，AI 会开始写作。

## 5. 使用剧情引擎（可选）

初始化剧情世界：
```bash
novel-agent plot init -p my-novel
```

运行一个场景：
```bash
novel-agent plot scene -p my-novel -d "李云飞在山中遇到一位神秘老者"
```

## 6. 启动 Web UI（可选）

```bash
novel-agent web run --port 8765
```

然后在浏览器打开 http://localhost:8765

## 常见问题

**Q: Provider 测试失败？**
```bash
# 检查 API Key
novel-agent provider list

# 重新添加
novel-agent provider remove <name>
novel-agent provider add <name> ...
```

**Q: 写作时记忆没有更新？**
```bash
# 查看记忆
novel-agent memory list -p my-novel -c 李云飞
```

**Q: Token 消耗太大？**
```bash
# 查看调用统计
novel-agent logs stats
```
