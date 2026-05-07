# Chatbox Provider 架构参考

## 来源

`E:\github创意项目\chatbox\docs\adding-provider.md`  
`E:\github创意项目\chatbox\docs\adding-new-provider.md`

## 核心模式

Chatbox 使用**注册表(Registry)模式**添加 Provider：

1. 在 `types.ts` 添加 Enum 值
2. 创建 Provider 定义文件 (使用 `defineProvider()`)
3. 创建 Model 类文件
4. 在 `providers/index.ts` 副作用导入

## Provider 定义结构

```typescript
defineProvider({
  id: ModelProviderEnum.YourProvider,
  name: 'Your Provider',
  type: ModelProviderType.OpenAI,  // OpenAI | Claude | Gemini
  description: '...',
  urls: {
    website: 'https://...',
    apiKey: 'https://...',
    docs: 'https://...',
  },
  defaultSettings: {
    apiHost: 'https://api.yourprovider.com',
    models: [
      {
        modelId: 'model-v1',
        contextWindow: 128_000,
        maxOutput: 4_096,
        capabilities: ['vision', 'tool_use'],
      },
    ],
  },
  createModel: (config) => new YourProvider({...}, config.dependencies),
  getDisplayName: (modelId, providerSettings) => '...',
})
```

## OpenAI 兼容 Provider 模板

```typescript
// src/shared/providers/definitions/models/your-provider.ts
import { OpenAICompatible } from '@shared/models/openai-compatible'

export default class YourProvider extends OpenAICompatible {
  public name = 'YourProvider'

  constructor(options, dependencies) {
    super({
      apiKey: options.apiKey,
      apiHost: 'https://api.yourprovider.com/v1',
      model: options.model,
      temperature: options.temperature,
      topP: options.topP,
      maxOutputTokens: options.maxOutputTokens,
      stream: options.stream,
    }, dependencies)
  }
}
```

## Provider 注册流程

```
用户添加 Provider:
1. 输入 API Key 和 Base URL
2. 测试连接 (发送 /models 请求)
3. 获取可用模型列表
4. 保存到 providers.yaml
5. 运行时通过 defineProvider() 注册
```

## 关键文件

| 文件 | 作用 |
|------|------|
| `src/shared/types.ts` | ModelProviderEnum 定义 |
| `src/shared/providers/definitions/models/*.ts` | 各 Provider 的 Model 类 |
| `src/shared/providers/definitions/*.ts` | Provider 定义 |
| `src/shared/providers/index.ts` | 注册表入口 |
| `src/shared/providers/registry.ts` | defineProvider() 实现 |
