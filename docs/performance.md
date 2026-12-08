# S3.3-T4本地任务创建测量

## 2026-12-05 本机补充测量

沿用既有50次任务创建脚本（5次预热、并发1、真实登录/CSRF/HTTP/PostgreSQL），50/50响应202及Schema有效，失败0；p50 39.01ms、p95 208.75ms、最小33.21ms、最大572.43ms、平均68.96ms。本次不沿用历史较快结果作为当前结论，也不据单轮波动断言根因。原始报告位于data/s33-performance/fd48f49f-03b7-40c8-8c99-62f24b37c393/report.json，专用账号/会话/owner已清理。

结合[100条JD真实建索引与重建](real-corpus-2026-12-05.md)，对评测集中的resume-01、resume-03、resume-04生成合成PDF字节，经实际IsolatedParser解析再登记解析产物，顺序执行真实analysis-v4。保留现有模型和embedding配置，另建独立配置版本，将recall.limit从20限定为6以让36条要求落在既有maxJudgments=40内；未扩大预算。这次测量不含HTTP文件上传/原文件存储，真实上传由4项前端冒烟覆盖。

| 样本 | 状态 | 含PDF解析/登记/创建的耗时 | 任务执行记账 | 完成要求 |
|---|---|---|---|---|
| resume-01 | SUCCEEDED | 34.462秒 | 29.617秒 | 36/36 |
| resume-03 | SUCCEEDED | 29.264秒 | 28.605秒 | 36/36 |
| resume-04 | SUCCEEDED | 31.775秒 | 31.152秒 | 36/36 |

每份6个候选全部完成，无处理失败/截断/警告，重投不增加模型调用；只验证工程完成状态，不把unknown算作人工质量标签。3个任务顺序执行，内部MATCH按现有并发3；不是并发用户/长期压测，没有用3样本估计总体p95。

整次索引、查询和分析共24次模型调用、209次embedding调用，均首次成功无重试。服务商usage报告模型22829输入/9980输出tokens，embedding21078输入tokens，实际costMicros全部null。全局预留累计233次调用、787304 tokens、4490 costMicros，低于本轮100万tokens/10000 costMicros/260次/45分钟限制；预留数不是实付金额，不是实际账单上限保证。主流程475.739秒，含清理命令483.198秒，全部临时数据和两个向量集合已清理且基线一致。

仍待：人工标注后的质量/Recall@K、大规模与并发/长期负载、服务商账单核对、目标服务器容量/TLS/OS及L1/L2复验。原始安全汇总路径见索引记录。

## 2026-11-28 历史测量

2026-11-28运行`pnpm run performance:tasks`，入口为[专用测量脚本](../test/integration/task-performance.fixture.ts)。真实production装配、账号登录后的Cookie/CSRF、HTTP和PostgreSQL；冻结一份合成简历和一个已发布JD，每次使用不同幂等键。并发1，5次预热后测50次；不启动任务消费者、不调用模型/embedding，登录与应用启动不计入创建时延。脚本保存逐请求状态/耗时，并核对56个分析与56条分析Outbox（含初始种子和预热）同库存在。

| 项目 | 实测 |
|---|---|
| 环境 | 本机Windows、Node24.22.3、本项目Docker PostgreSQL与原有机械盘数据卷 |
| 正式样本 | 50，HTTP202与响应Schema全部通过，失败0 |
| 最小 / p50 | 27.27ms / 38.60ms |
| p95 / 最大 | 49.81ms / 105.15ms |
| 均值 | 38.76ms |
| 分位数 | nearest rank：升序第ceil(n×p)项，不插值 |
| 真实分析耗时、token、费用 | 未测，待真实模型/embedding Key及统一验收；没有以0冒充 |

记录位于本机data/s33-performance/c8bfbcd1-6dd6-4f40-85ba-42a50e418edb/report.json，日志data/s33-t4-performance.log；manifest的cleaned=true，账号/会话、精确owner的简历/JD/任务/Outbox已清理，未发布测试消息或创建向量。清理前后核验项目实例及网络，若检测到Worker尝试则拒绝删除并保留清单。

该样本只说明这次本地创建路径；同输入、单账号、顺序访问、预热及loopback HTTP都限制了代表性。未测TLS、并发用户、长期负载、真实岗位规模或端到端分析预算，不构成p95<1秒的生产保证，不解除SocketTimeout或L1/L2。
