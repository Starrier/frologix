# Tool Sandbox 与入口守卫

本文说明两件事：

1. **`entry_guard` 是什么**（图的第一道门）  
2. **Tool Sandbox 技术设计、用法、场景与收益**（工具外呼的隔离层）

---

## 1. `entry_guard` 是什么？

`entry_guard` = **进意图 / 路由之前的入口守卫节点**（`nodes.entry_guard`）。

它不回答业务问题，只做「能不能继续自动客服」的判定。

### 在图里的位置

```text
用户消息
   ↓
entry_guard          ← 入口守卫（本节点）
   ├─ human_wait     （已在人工队列）
   ├─ human_handoff  （敏感 / 明确要人工）
   └─ intent_sentiment → router → …
```

### 它具体做什么

| 步骤 | 行为 |
|------|------|
| 1. 文本归一 | 调用 `normalize_user_text`（全半角、空白折叠），写回 `user_input` |
| 2. 人工会话短路 | 若已 `human_pending` / `human_mode` / 等待坐席 → `human_wait` |
| 3. 敏感策略 | `cs_policy.yaml` 的 `sensitive_patterns`（越狱、骗密钥等）→ 转人工 |
| 4. 转人工关键词 | 「转人工」「客服」「退款」等 → 转人工 |
| 5. 放行 | `next_step = intent_sentiment` |

### 和 Tool Sandbox 的分工

| 组件 | 管什么 | 不管什么 |
|------|--------|----------|
| **entry_guard** | 用户话术是否允许进入自动链路 | 工具打不打 BFF |
| **Tool Sandbox** | 工具是否允许外呼、是否 dry-run | 用户意图分类 |

一句话：`entry_guard` 挡的是 **「这句该不该给机器人」**；Sandbox 挡的是 **「机器人工具该不该碰真实业务」**。

---

## 2. Tool Sandbox 技术说明

### 2.1 目标

在 **不引入代码执行沙箱（E2B/Modal）** 的前提下，为客服 Agent 的 **工具调用** 提供：

- **Allowlist**：未登记工具直接拒绝  
- **Dry-run**：`CS_AGENT_SANDBOX=true`（默认）时不请求真实 BFF  
- **超时上限**：`CS_TOOL_TIMEOUT_SECONDS` 封顶 30s  

适合本仓库：FAQ + 订单查询，没有任意 `code_exec`。

### 2.2 代码位置

| 路径 | 职责 |
|------|------|
| `src/frologix/security/tool_sandbox.py` | `invoke` / `is_sandbox_mode` / allowlist / timeout |
| `src/frologix/agent/order_tools.py` | `lookup_*` 经 `invoke(live_fn, sandbox_fn)` |
| `src/frologix/agent/nodes.py` → `tool_executor` | 配送提示也走 sandbox；订单校验仍在工具前 |

### 2.3 调用关系

```text
router → tool_executor
            ├─ validate_order_number（本地，不经 BFF）
            └─ lookup_order_summary / lookup_recent_orders / delivery_hint
                    └─ tool_sandbox.invoke(tool_name, live_fn, sandbox_fn)
                            ├─ sandbox=true  → sandbox_fn（demo）
                            └─ sandbox=false → live_fn（可打 BFF）
```

### 2.4 配置

| 变量 | 默认 | 含义 |
|------|------|------|
| `CS_AGENT_SANDBOX` | `true` | 强制 dry-run，即使配置了 BFF 也不外呼 |
| `CS_TOOL_TIMEOUT_SECONDS` | `8` | live 请求超时，最大 30 |
| `FROLOGIX_BFF_INTERNAL_URL` | 空 | live 模式下的业务基址 |

```bash
# 学习 / 演示（推荐默认）
export CS_AGENT_SANDBOX=true

# 联调真实 BFF
export CS_AGENT_SANDBOX=false
export FROLOGIX_BFF_INTERNAL_URL=http://127.0.0.1:8080
export FROLOGIX_INTERNAL_TOKEN=...
```

健康检查字段：`agent_health()` → `agentSandbox: true|false`。

### 2.5 白名单工具

当前允许：

- `order_summary`
- `recent_orders`
- `delivery_hint`

新增工具时：在 `ALLOWED_TOOLS` 登记，并提供 `live_fn` + `sandbox_fn`。

### 2.6 与「无 BFF」旧行为的关系

| 条件 | 行为 |
|------|------|
| `CS_AGENT_SANDBOX=true` | 永远 demo，**即使**配了 BFF URL |
| `CS_AGENT_SANDBOX=false` 且无 BFF | live_fn 内仍回退 demo（本地可跑） |
| `CS_AGENT_SANDBOX=false` 且有 BFF | 真实 HTTP |

---

## 3. 场景与收益

### 场景 A：开源学习者本地跑通

- **做法**：默认 sandbox=on，用 `DEMO20260001` 测意图 → 工具 → 回复  
- **收益**：零依赖、零误打生产、CI/clone 即可测工具路径  

### 场景 B：改意图 / 路由 / 归一，但不想动业务系统

- **做法**：sandbox=on，专注改 `intent` / `entry_guard` / FAQ  
- **收益**：工具结果稳定可预期，A/B 实验不受 BFF 抖动影响  

### 场景 C：联调订单 BFF

- **做法**：`CS_AGENT_SANDBOX=false` + BFF URL + token  
- **收益**：一条开关切真实链路；超时仍被 sandbox 层封顶  

### 场景 D：防「配错 URL 误伤生产」

- **做法**：仓库 / 学习文档默认 sandbox=true  
- **收益**：即使 `.env` 里误贴了生产 BFF，dry-run 也不会发出请求  

### 场景 E：审计与演示

- **做法**：demo 响应带 `"sandbox": true` 标记；回复可含 `[sandbox]` 前缀（查无/配送）  
- **收益**：演示环境一眼可辨「非真实业务数据」  

### 收益一览

| 收益 | 说明 |
|------|------|
| 安全默认 | 学习包默认不外呼 |
| 爆炸半径可控 | 白名单 + 超时 |
| 路径清晰 | 入口守卫 ≠ 工具沙箱，职责分离 |
| 可测 | 单测可强制 sandbox on/off |
| 低成本 | 无容器 / 无第三方沙箱账单 |

### 非目标（刻意不做）

- 不隔离任意 Python/Shell（无 code agent）  
- 不替代 BFF 侧鉴权（仍须 `FROLOGIX_INTERNAL_TOKEN` + BFF 校验）  
- 不替代 HITL（HITL 管「发出去的话」，Sandbox 管「打出去的工具」）  

---

## 4. 自测清单

```bash
# sandbox 默认
pytest -q tests/test_tool_sandbox.py

# 手动
CS_AGENT_SANDBOX=true python examples/chat_cli.py
# 输入：帮我查订单号 DEMO20260001
```

期望：返回演示配送中状态，且不访问外网 BFF。
