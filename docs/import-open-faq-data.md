# 接入开源 FAQ 数据：通用流程

本文说明：如何把公开数据集接到 Frologix 知识库。  
核心结论：**内容能直接用，文件格式一般不能直接丢进去**，需要先转成项目约定的 FAQ 结构。

---

## 1. 为什么不能“直接用”

开源数据常见形态：

| 常见来源形态 | 例子 |
|--------------|------|
| CSV / TSV | 两列 `query,response` |
| JSONL | 每行一条 `{"q": "...", "a": "..."}` |
| Hugging Face Dataset | 字段名各异：`question` / `query` / `title` |
| 多轮对话 | JDDC 一类，一轮多句，不是一对 FAQ |

Frologix 知识库认的是固定结构（见 `examples/sample_faqs.json`）：

```json
{
  "knowledgeBaseId": "default",
  "items": [
    {
      "faqId": "faq-001",
      "question": "配送多久能到？",
      "answer": "一般同城 2 小时内送达……"
    }
  ]
}
```

字段要求：

| 字段 | 是否必须 | 说明 |
|------|----------|------|
| `knowledgeBaseId` | 建议有 | 知识库命名空间，检索时要一致 |
| `items[].question` | 是 | 用户问题 / 标准问 |
| `items[].answer` | 是 | 标准答；空问或空答会被跳过 |
| `items[].faqId` | 建议有 | 没有时会用 `id` 或序号兜底 |

所以流程永远是：**选数据 → 看协议 → 清洗 → 映射字段 → 写入 JSON → sync → 抽检**。

---

## 2. 端到端流程（推荐）

```text
① 选型
   └─ 场景匹配？许可证允许二次使用？体量是否合适？

② 抽样看 schema
   └─ 列出原始字段；确认是 FAQ 对，还是多轮对话

③ 清洗与过滤
   └─ 去空、去重、截断过长文本、去掉明显噪声/PII

④ Schema 映射（ETL）
   └─ 原始字段 → question / answer / faqId
   └─ 输出 examples/xxx_faqs.json

⑤ 导入知识库
   └─ CLI 本地加载，或 POST /api/v1/knowledge/faq-sync

⑥ 抽检与调参
   └─ 用真实问法测检索；必要时改 embedding / 阈值
```

### ① 选型

优先选「已经是问答对」的数据，少做对话抽取：

| 数据集 | 适合程度 | 备注 |
|--------|----------|------|
| Chinese-EcomQA | ★★★★★ | 中文电商 FAQ，最贴近客服 |
| MFAQ | ★★★★ | 多语 FAQ，体量大，需筛语言/质量 |
| JDDC | ★★★ | 多轮对话，要先抽成 Q-A |
| WikiHow QA | ★★★ | How-to 百科，偏说明文 |

选型清单：

- [ ] 许可证允许学习 / 演示 / 再分发（按你的发布目标核对）
- [ ] 语言与业务接近（电商客服、物流、售后等）
- [ ] 先小样本（几百条）验证链路，再全量

### ② 抽样看 schema

下载后先看 10～20 条，回答三个问题：

1. 哪一列是「问」？哪一列是「答」？
2. 一条记录是否已经是完整 FAQ，还是一段对话？
3. 有没有现成的稳定 ID？没有就自己生成。

### ③ 清洗与过滤

最低限度建议：

- 去掉 `question` / `answer` 为空或过短的条目
- 按 `(question, answer)` 或规范化后的 question 去重
- 控制单条长度（例如 answer 过长可截断或拆条）
- 去掉明显个人隐私、真实订单号、手机号（开源演示尤其重要）

### ④ Schema 映射（ETL）

伪代码示意：

```python
# 伪代码：把开源记录转成 Frologix FAQ JSON
out = {"knowledgeBaseId": "ecom", "items": []}

for i, row in enumerate(raw_rows):
    q = (row.get("query") or row.get("question") or "").strip()
    a = (row.get("response") or row.get("answer") or "").strip()
    if not q or not a:
        continue
    out["items"].append({
        "faqId": row.get("id") or f"ecom-{i:05d}",
        "question": q,
        "answer": a,
    })
```

输出文件建议放在：

```text
examples/
  sample_faqs.json          # 内置演示（小）
  chinese_ecom_faqs.json    # 你转换后的开源数据（可 gitignore 大文件）
```

> 大文件不要强行塞进 Git：可放到 Release / 对象存储，仓库只保留转换脚本 + 小样本。

### ⑤ 导入知识库

**方式 A：CLI（本地学习）**

把 `examples/chat_cli.py` 里的路径改成你的 JSON，或写一个同样调用：

```python
store.replace_all(kb, items)
sync_faq_entries_to_retriever(kb, items)
```

**方式 B：HTTP sync**

```bash
curl -s http://127.0.0.1:5001/api/v1/knowledge/faq-sync \
  -H 'Content-Type: application/json' \
  -d @examples/chinese_ecom_faqs.json
```

请求体与文件结构一致：`knowledgeBaseId` + `items[]`。

注意：对话时 `knowledgeBaseId` 必须与同步时一致，否则检索不到。

### ⑥ 抽检与调参

导入后至少测三类问题：

1. **原问复述**：几乎原样问，应命中对应 FAQ  
2. **改写问法**：同义改写，看 hybrid / embedding 是否仍能召回  
3. **无关问题**：应低分或转人工，避免胡答  

可调点（本项目）：

- `CS_EMBEDDING_PROVIDER=hash|semantic`
- FAQ 文本质量（标准问是否覆盖真实说法）
- top_k / 阈值（检索与 grounded gate）

---

## 3. 两类数据的差异

```text
【FAQ 对数据】Chinese-EcomQA / MFAQ
  原始 → 字段映射 → FAQ JSON → sync
  （推荐，成本低）

【多轮对话】JDDC
  原始对话 → 抽「用户问 + 客服答」 → 清洗 → FAQ JSON → sync
  （额外一步：对话 → FAQ）
```

多轮抽取时常见规则：

- 取相邻的「用户一句 + 客服一句」
- 或取会话里最后一次有效问答
- 丢弃寒暄、纯确认（“好的”“嗯”）

---

## 4. 和本仓库的对应关系

| 步骤 | 代码 / 入口 |
|------|-------------|
| 目标 schema | `examples/sample_faqs.json` |
| 内存写入 + 建索引 | `FaqKnowledgeStore.replace_all` |
| 检索侧同步 | `sync_faq_entries_to_retriever` |
| HTTP 导入 | `POST /api/v1/knowledge/faq-sync`（`server/app.py`） |
| 本地对话验证 | `python examples/chat_cli.py` |

---

## 5. 开源协作注意点

- 不要把带真实密钥、客户隐私的数据提交到仓库  
- 在 README / 数据说明里写清：**数据来源、许可证、是否改动**  
- 大语料用「脚本下载 + 本地转换」，仓库只放小样本  
- Attribution：按数据集要求引用论文 / Hugging Face 链接  

---

## 6. 一页 checklist（分享用）

```text
[ ] 选好数据集 + 确认许可证
[ ] 抽样确认「问」「答」字段
[ ] 清洗：空值 / 去重 / 长度 / PII
[ ] 映射为 knowledgeBaseId + items[{faqId, question, answer}]
[ ] 写入 JSON（大文件不进 Git）
[ ] faq-sync 或 CLI 加载
[ ] 用原问 / 改写问 / 无关问抽检
[ ] 文档注明来源与转换方式
```

---

## 7. 最小心智模型

```text
开源数据 ≠ Frologix 知识库文件
开源数据 = 原材料
转换脚本 = ETL
FAQ JSON  = 本项目可直接 sync 的成品
```

记住这句话即可：**先对齐 schema，再谈检索效果。**
