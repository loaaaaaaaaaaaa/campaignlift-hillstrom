# CampaignLift 业务口径与项目边界

## 一句话定位

> 基于 Hillstrom 三臂随机邮件实验，识别不同客户对男装邮件、女装邮件和不发送邮件的增量价值，在预算与毛利约束下完成 Uplift 圈人和经营决策。

## 业务漏斗

```text
随机实验分组
→ 邮件触达 / 不发送
→ visit：是否访问
→ conversion：是否购买
→ spend：消费金额
```

需要同时分析：

- 整体 visit rate；
- 整体 conversion rate；
- 每次发送带来的访问增量；
- 每次发送带来的购买增量；
- 人均消费 `spend / 组人数`；
- 转化者客单价 `spend / conversion 人数`；
- 增量消费金额；
- 假设毛利和发送成本下的增量利润。

## 三种实验动作

- `Mens E-Mail`：男装商品邮件；
- `Womens E-Mail`：女装商品邮件；
- `No E-Mail`：无邮件对照组。

注意：`mens` 和 `womens` 是客户历史品类购买特征，不代表客户生理性别；男装邮件也不等于只发给男性。

## 事前特征与事后结果

### 可用于活动前圈人和建模

- `recency`：最近购买时间；
- `history_segment`：历史消费档位；
- `history`：历史消费金额；
- `mens`、`womens`：历史品类购买；
- `zip_code`：城乡；
- `newbie`：新老客；
- `channel`：Phone / Web / Multichannel。

### 只能作为实验后结果或诊断

- `visit`
- `conversion`
- `spend`

禁止使用实验后的 `visit`、`conversion`、`spend` 作为活动前圈人条件。

## 目标策略

不是“预测谁基础转化率最高”，而是对每个客户在三种动作中选择预期增量价值最高的动作：

```text
policy(x) = argmax_a [
    uplift_a(x) × expected_value
    - treatment_cost_a
]
```

其中：

- `uplift_a(x)` 可由多 treatment CATE 模型估计；
- `expected_value` 可以暂用消费金额或假设毛利后价值；
- `treatment_cost` 对无邮件为 0，对邮件为明确假设；
- 所有参数都要做敏感性分析。

## 关键评估指标

- SRM 样本比例卡方检验；
- 实验前关键特征的组间平衡 SMD；
- visit / conversion 的绝对提升、相对提升和 95% CI；
- spend 的均值差异和 Bootstrap 置信区间；
- Qini / AUUC；
- 策略价值：个性化策略 vs 全量发男装 vs 全量发女装 vs 不发；
- 预算约束下发送人数、增量购买和增量利润。

## 边界与反幻觉原则

1. 公开数据不是某家真实公司当前经营数据；
2. 数据没有发送成本、毛利和长期价值字段，这些必须标记为假设；
3. `spend` 是收入口径，不是利润；
4. 三臂比较需要多重比较控制；
5. 分层不能切得太碎，避免小样本噪声；
6. AI 不负责计算指标、校验显著性或编造业务结论。

