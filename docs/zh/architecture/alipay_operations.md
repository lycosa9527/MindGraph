# 支付宝上线与对账

**中文** · [English](../../architecture/alipay_operations.md)

MindGraph 通过支付宝电脑网站支付销售人民币商品。目录与协议需要 `FEATURE_MARKETS`；一次性思维币包需要 `FEATURE_THINKING_COINS`。任一开关都会让共享回调和对账 worker 继续运行。在所有未结清付款结清之前，至少保留一个开关开启。不要用沙箱应用对接生产数据库。

## 上线前

1. 备份 PostgreSQL。在恢复副本上，用能读取全部付款行的角色核对这些计数。每条查询都应返回 **零行**。对照支付宝对账单解决冲突并保留审计轨迹；修订 `0194` 在遇到重复时会故意失败，而不是删除它们。

   ```sql
   SELECT trade_no, count(*) FROM market_payments
     WHERE trade_no IS NOT NULL GROUP BY trade_no HAVING count(*) > 1;
   SELECT notify_id, count(*) FROM market_payments
     WHERE notify_id IS NOT NULL GROUP BY notify_id HAVING count(*) > 1;
   SELECT alipay_agreement_id, count(*) FROM market_subscriptions
     WHERE alipay_agreement_id IS NOT NULL GROUP BY alipay_agreement_id HAVING count(*) > 1;
   SELECT user_id, listing_id, count(*) FROM market_subscriptions
     WHERE status IN ('pending', 'active', 'past_due')
     GROUP BY user_id, listing_id HAVING count(*) > 1;
   SELECT ref_id, count(*) FROM thinking_coin_ledger
     WHERE reason = 'alipay_purchase' AND ref_type = 'market_order' AND ref_id IS NOT NULL
     GROUP BY ref_id HAVING count(*) > 1;
   ```

   另行审查签约时授予、但没有记录付款的旧访问。在更改访问之前，对照商户对账单对账。迁移 `0194` 不会撤销这些授权。

   ```sql
   SELECT s.id, s.user_id, s.listing_id, e.expires_at
   FROM market_subscriptions s JOIN market_entitlements e ON e.subscription_id = s.id
   WHERE NOT EXISTS (
     SELECT 1 FROM market_orders o WHERE o.subscription_id = s.id AND o.status = 'paid'
   );
   ```

2. 为创建索引和回填安排维护窗口。停止旧写入方，将 Alembic 应用到 `0194`，然后一起发布后端和前端。回滚该迁移会移除审查和调度元数据；请先导出未完成的审查记录。
3. 将 `ALIPAY_APP_ID`、`ALIPAY_SANDBOX=false`、`ALIPAY_NOTIFY_BASE_URL` 和 `EXTERNAL_BASE_URL` 设为正式应用和公网 HTTPS 源。使用 `env.example` 中的凭据模式。公钥模式通过 `ALIPAY_SELLER_ID` 提供卖家 PID；证书模式若应用证书未标识卖家 PID，也要提供。确认商户已开通 电脑网站支付。
4. 确认已发布的目录、价格和币数量。种子 `demo-` 商品被排除。无效的已存目录会暂停购买，直到管理员重新发布。早于条款快照的现有协议依赖其原始商品：保留那些价格和周期。

## 在独立沙箱中验收

- 在公网通知源下登记 `POST /api/markets/payments/alipay/notify`。确认已支付订单返回纯文本 `success`、一行付款记录，以及恰好一次钱包入账或访问授权。重复投递后再检查一次。
- 思维币结账后浏览器返回 `/thinking-coins/upgrade`。目录结账返回 `/mindgraph`。协议签约返回 `/thinking-coins/upgrade`。
- 在 15 分钟内提交同一币包两次：商户号必须一致。重新打开收银台不得延长截止时间。
- 完成付款但不返回站点。确认在回调延迟时通过交易查询恢复。已过期的未支付结账不能重新打开；本地过期后迟到确认的扣款仍只结算一次。若支付宝已经报告 `TRADE_CLOSED`，冲突的成功必须进入人工审查，且不发放思维币或访问。
- 仅签约协议不是扣款。在发布订阅之前，确认商户的周期收款安排确实会生成带有 `agreement_no`、`out_trade_no` 和 `trade_no` 的已支付交易通知。本服务处理签约、解约和结算，不发起计划扣款。在沙箱中设置 `ALIPAY_RECURRING_COLLECTION_ENABLED=true` 以测试解约和续费。在外部收款方核验之前，生产保持关闭。`FEATURE_MARKETS` 开启时，即使新签约关闭，现有协议仍可查看和解约。

## 运维

按商户号、网关交易号、金额和币种，将支付宝日对账单与 `market_orders` 和 `market_payments` 比对。`paid_at` 是 MindGraph 记录付款的 UTC 时间，不是提供方对账单日期。在思维币订单面板中审查异常，或查询：

```sql
SELECT id, out_trade_no, alipay_trade_no, status, amount_minor, gateway_closed_at, review_reason, next_query_at
FROM market_orders
WHERE review_reason IS NOT NULL OR next_query_at < (now() AT TIME ZONE 'UTC') - interval '5 minutes'
ORDER BY id;
```

对逾期工作、`[Markets]` 结算错误以及任何新的审查原因告警。Worker 每 30 秒认领到期订单。首次查询在两分钟后到期；未解决订单在三分钟后重试。24 小时后，即使支付宝配置曾不可用，`unresolved_trade` 也需要对账单对账。仅本地 `closed` 状态不能证明支付宝没有收款。`gateway_closed_at` 记录 MindGraph 观察到未支付网关关闭的时间。对于 `payment_after_closure`，将冲突事件与对账单匹配，并在授予任何内容之前检查退款。

`coin_credit_mismatch` 标记历史已支付订单中缺失或不一致的入账。`refund` 和 `payment_after_cancellation` 需要商户审查。在批准任何调整之前，检查部分退款、已花费的入账以及已使用的访问。保留原始购买账本条目；不要重放结账或手动翻转状态来发放入账。审查标志不会发起退款或追回思维币。
