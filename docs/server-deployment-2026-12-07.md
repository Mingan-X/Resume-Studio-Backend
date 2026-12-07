# 2026-12-07 空库部署执行记录

范围：S3.3-T7/T8/T9，用户明确继续12月6日的部署。当前进行中，不代表上线验收完成。

- 目标：154.201.83.183，resume.minganx.top，现有1Panel管理入口和证书。
- 本地数据保留不迁移；独立业务PostgreSQL/RabbitMQ/Qdrant与文件目录；共享Langfuse建立独立项目及密钥。
- 本地独立Langfuse保持原53000和容器归属检查；线上显式`LANGFUSE_DEPLOYMENT=shared`，仅允许127.0.0.1:18300，必须指定项目ID，禁止khub-local。共享模式每次导出前和删除前验证项目API返回的唯一项目与配置一致，失败关闭该操作。应用Docker元数据代理仍不能查看知识库资源。
- 每个启用账号需独立publisher和两个reconciler；增加基础设施owner专用publisher处理隔离消息。
- 前端Compose增加behind-panel覆盖，仅绑定回环18082，保留严格CSP、缓存、SPA、API404、SSE与上传限制；外层TLS、内层转发协议固定https。
- 官方镜像摘要在目标机核实：Node24.22.3 bookworm-slim 873f586f…；Docker CLI29.10.1 4e60c316…；nginx1.30.8 755983e0…，完整引用写入发布工作流/运行配置。
- 基础测试、完整集成、镜像扫描、Linux信号、备份/回滚、登录与真实模型合成流程待执行，证据后续追加。人工质量和规模容量不由此次上线自动验收。

## 发布前发现与处置

- 首轮Linux镜像测试156/159，缺docs/openapi.json和临时data父目录；补齐镜像资源，配置测试改用系统临时目录，干净CI不再依赖本机未追踪目录。
- Trivy0.77.0首轮发现6项Debian高危、26项Node包高危及Compose内1项高危。Debian通过镜像构建时安全更新处理；26项包来自镜像自带的npm/yarn工具链（应用锁文件已有较新版本），运行镜像移除未使用的全局包管理器，构建阶段继续冻结安装。
- Compose5.8.1仍含x/net0.60.0。官方GHSA-75pg-wvh3-34jr说明CVE-2026-78661位于HTML解析器的文本拼接路径；当前应用仅运行可信本地Compose配置及JSON元数据归属查询，不接收任意Compose/HTML输入。对唯一Compose二进制登记临时例外，2027-01-06到期，不豁免应用和其他包，不宣称扫描零漏洞。后续官方Compose修复版本发布后更新并移除例外。
- 36e39b3的目标基础第一轮159/159；第二轮158/159，DOCX损坏文件预期CORRUPT_FILE却收到PARSER_RESOURCE_MONITOR_FAILED。Linux /proc在进程退出的僵尸阶段无VmRSS，Node尚未收到close，监控误判并覆盖解析结果。修复为仅已退出状态或ENOENT/ESRCH等待正常close，活进程缺失RSS继续失败关闭；原超时、内存上限及结束等待不变。目标失败日志保留，最终版本需重新连续回归。
