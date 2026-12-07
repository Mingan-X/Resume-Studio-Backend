# 2026-12-07 空库部署执行记录

范围：S3.3-T7/T8/T9，用户明确继续12月6日的部署。当前进行中，不代表上线验收完成。

- 目标：154.201.83.183，resume.minganx.top，现有1Panel管理入口和证书。
- 本地数据保留不迁移；独立业务PostgreSQL/RabbitMQ/Qdrant与文件目录；共享Langfuse建立独立项目及密钥。
- 本地独立Langfuse保持原53000和容器归属检查；线上显式`LANGFUSE_DEPLOYMENT=shared`，仅允许127.0.0.1:18300，必须指定项目ID，禁止khub-local。共享模式每次导出前和删除前验证项目API返回的唯一项目与配置一致，失败关闭该操作。应用Docker元数据代理仍不能查看知识库资源。
- 每个启用账号需独立publisher和两个reconciler；增加基础设施owner专用publisher处理隔离消息。
- 前端Compose增加behind-panel覆盖，仅绑定回环18082，保留严格CSP、缓存、SPA、API404、SSE与上传限制；外层TLS、内层转发协议固定https。
- 官方镜像摘要在目标机核实：Node24.22.3 bookworm-slim 873f586f…；Docker CLI29.10.1 4e60c316…；nginx1.30.8 755983e0…，完整引用写入发布工作流/运行配置。
- 基础测试、完整集成、镜像扫描、Linux信号、备份/回滚、登录与真实模型合成流程待执行，证据后续追加。人工质量和规模容量不由此次上线自动验收。
