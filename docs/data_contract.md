# Hillstrom 数据契约

## 文件位置

下载的 CSV 放在 `data/raw/`，脚本会自动寻找第一个 `.csv` 文件。

## 预期字段

| 字段 | 类型 | 用途 |
|---|---|---|
| `recency` | 数值/分段 | 最近一次购买距今时间 |
| `history_segment` | 分类 | 历史消费档位 |
| `history` | 数值 | 历史消费金额 |
| `mens` | 0/1 | 历史是否有男装消费 |
| `womens` | 0/1 | 历史是否有女装消费 |
| `zip_code` | 分类 | 城乡类型 |
| `newbie` | 0/1 | 是否新客 |
| `channel` | 分类 | 历史购买渠道 |
| `segment` | 分类 | 实验分组：男装邮件、女装邮件、无邮件 |
| `visit` | 0/1 | 实验后是否访问 |
| `conversion` | 0/1 | 实验后是否购买 |
| `spend` | 数值 | 消费金额 |

## 基础质量检查

- 行数应接近 64,000；
- 实验三组人数应大致均衡；
- `visit`、`conversion`、`mens`、`womens`、`newbie` 应为 0/1；
- `spend >= 0`；
- 检查转化但未访问、消费但未转化等不一致；
- 检查完全重复记录；
- 检查缺失值。

## 防泄漏规则

实验前特征：

```text
recency, history_segment, history, mens, womens,
zip_code, newbie, channel
```

实验后结果：

```text
visit, conversion, spend
```

禁止把实验后字段放入事前圈人规则或模型特征。

