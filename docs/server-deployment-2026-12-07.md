# 2026-12-07 空库部署执行记录

范围：S3.3-T7/T8/T9，用户明确继续12月6日的部署。当前已完成约定空库上线与本轮工程验收；人工质量与规模负载仍待验收。

- 目标：154.201.83.183，resume.minganx.top，现有1Panel管理入口和证书。
- 本地数据保留不迁移；独立业务PostgreSQL/RabbitMQ/Qdrant与文件目录；共享Langfuse建立独立项目及密钥。
- 本地独立Langfuse保持原53000和容器归属检查；线上显式`LANGFUSE_DEPLOYMENT=shared`，仅允许127.0.0.1:18300，必须指定项目ID，禁止khub-local。共享模式每次导出前和删除前验证项目API返回的唯一项目与配置一致，失败关闭该操作。应用Docker元数据代理仍不能查看知识库资源。
- 每个启用账号需独立publisher和两个reconciler；增加基础设施owner专用publisher处理隔离消息。
- 前端Compose增加behind-panel覆盖，仅绑定回环18082，保留严格CSP、缓存、SPA、API404、SSE与上传限制；外层TLS、内层转发协议固定https。
- 官方镜像摘要在目标机核实：Node24.22.3 bookworm-slim 873f586f…；Docker CLI29.10.1 4e60c316…；nginx1.30.8 755983e0…，完整引用写入发布工作流/运行配置。
- 启动时计划：基础测试、完整集成、镜像扫描、Linux信号、备份/回滚、登录与真实模型合成流程；实际执行与剩余边界见下文“最终结果”。人工质量和规模容量不由此次上线自动验收。

## 发布前发现与处置

- 首轮Linux镜像测试156/159，缺docs/openapi.json和临时data父目录；补齐镜像资源，配置测试改用系统临时目录，干净CI不再依赖本机未追踪目录。
- Trivy0.77.0首轮发现6项Debian高危、26项Node包高危及Compose内1项高危。Debian通过镜像构建时安全更新处理；26项包来自镜像自带的npm/yarn工具链（应用锁文件已有较新版本），运行镜像移除未使用的全局包管理器，构建阶段继续冻结安装。
- Compose5.8.1仍含x/net0.60.0。官方GHSA-75pg-wvh3-34jr说明CVE-2026-78661位于HTML解析器的文本拼接路径；当前应用仅运行可信本地Compose配置及JSON元数据归属查询，不接收任意Compose/HTML输入。对唯一Compose二进制登记临时例外，2027-01-06到期，不豁免应用和其他包，不宣称扫描零漏洞。后续官方Compose修复版本发布后更新并移除例外。
- 36e39b3的目标基础第一轮159/159；第二轮158/159，DOCX损坏文件预期CORRUPT_FILE却收到PARSER_RESOURCE_MONITOR_FAILED。Linux /proc在进程退出的僵尸阶段无VmRSS，Node尚未收到close，监控误判并覆盖解析结果。修复为仅已退出状态或ENOENT/ESRCH等待正常close，活进程缺失RSS继续失败关闭；原超时、内存上限及结束等待不变。目标失败日志保留，最终版本需重新连续回归。

## 最终结果

最终修订：收尾镜像47767234042再次触发PDF进程退出时RSS采样窗口；补丁d787940a5c3c9693439020336364ac2193e7c7be增加一次25ms有界复核，活进程持续不可读仍失败关闭。Code CI47768666409、镜像47768666661通过。目标隔离基础3×160、解析专项10×8，公网损坏PDF10次均返回CORRUPT_FILE、简历列表不变。最终镜像sha256:fdd89a4b67847bfead18a6dd9a0f99bed21ccf85961ae2c2431af28a73011f97；上一发布567f0a4保留。以下完整集成和真实业务证据属于主发布567f0a4，补丁只改解析监控，没有在已有业务数据的生产库重复破坏性集成测试。最终HTTPS/运行状态重新通过。

- 实际发布567f0a44a6640f052d5275d2f30955edb5f08689，镜像sha256:086e05088d3951ab9b1815abf89c809df46b47c0a9851122d9fbe4bddd307335；前端2e01b7fb6ac42569f1be147f019e897302697c22。CI47760306633、镜像47760306592通过，阶段分支已推送，稳定分支未合并。
- 最终目标基础3×160、完整集成2×154、部署专项通过；Qdrant准确临时集合创建137ms；隔离恢复业务45表/Checkpoint4表、文件hash、RabbitMQ定义一致。详细日志在/opt/resume-studio/evidence/verified-567f0a4；此前失败保留。
- 13个服务运行、5个定义healthcheck的均healthy；公网HTTPS、CSRF、上传、API404/ready隐藏、严格CSP、SSE通过；100条合成JD真实索引全部成功。
- 首次真实分析画像输入保守估算21366超过20000；用户确认模型预留改30000并使用新模型/分析配置版本。第二次因召回摘要超过Embedding1000预留失败；用户确认改2000、累计maxTokens4000。费用、模型、向量维度/版本、任务总预算未扩大，不重建索引。原PARTIAL/FAILED保留。
- 最终同一合成简历6岗位/36要求33.1秒SUCCEEDED，无warnings，14条SSE、幂等同任务；独立Langfuse成功任务7trace/7span。六维均unknown，表明工程链路完成，不表明质量通过。Rubric仍待人工审核。
- 前端A→B→A→原产物回退、Worker0.29秒正常退出/恢复、API与代理重启后报告hash/数量不变；systemd enabled/active。未整机断电，未后端跨版本回退。
- 临时管理容器已删除，GHCR退出。应用仅受限归属代理可见，不持有完整Docker socket。知识库健康200。
- 执行记录纠正：镜像内Compose实测5.8.0，调查时最新5.8.1也依赖x/net0.60.0；例外适用路径和到期不变。扫描范围为HIGH/CRITICAL已修复问题，保留已说明例外。
