# Resume Studio Backend

面向求职者的简历分析与岗位匹配项目的后端。目标是从简历中提取可定位的证据，生成六维能力画像，并结合岗位要求给出可解释的匹配结果与推荐。

前端位于独立仓库 [Resume-Studio-Frontend](https://github.com/Mingan-X/Resume-Studio-Frontend)。本地建议把两个仓库放在同一父目录下：

```text
Resume-Studio/
  Resume-Studio-Backend/    # 本仓库：API、Worker、数据与任务基础设施，接口契约真源
  Resume-Studio-Frontend/   # Vue 3 前端
```

## 当前状态

**截至2026-12-08，S1.1–S1.4已完成，S2.1–S3.4的可执行开发已实现；2026-12-07完成空库公网部署及约定工程验收，人工质量与最终统一验收仍待完成。** 入口为 https://resume.minganx.top 。报告、重算revision、SSE、账号会话、所有权与保留/删除执行器均已接线。维护者12月8日授权先合入稳定分支`master`并启用[CI/CD](docs/ci-cd.md)，压测、评测及已登记的其他延期验收项继续跟踪；合并不表示这些项目已通过。

12月7日验收版本为后端`d787940`、前端`2e01b7f`；之后发布版本以服务器release.json及Actions记录为准，后续发布不扩大原业务验收范围。该批100条合成岗位真实索引成功；6岗位、36项要求的合成简历分析33.1秒SUCCEEDED，14条SSE及7条可读trace通过核验。目标HTTPS、登录/CSRF、上传、报告重算、隔离恢复、前端回退及重启持久化通过；完整结果及镜像身份见[服务器部署记录](docs/server-deployment-2026-12-07.md)，运维入口见[发布手册](infra/release/README.md)。

仍待人工Rubric审核、准确率/Recall@K、真实费用、多用户/长期负载、读屏和全机/跨服务器恢复等验收；本次成功报告六维均为unknown，工程成功不代表语义质量通过。当前生产按单账号配置发布/对账进程，分析最多40项判断，100岗位全范围可能预算截断。镜像扫描保留Compose二进制的限定漏洞例外，2027-01-06到期。阶段状态和剩余门禁见[路线图](docs/development-roadmap.md)与[开发进度](docs/progress.md)。

2026-12-05本机的展示补齐、100条合成JD索引及3份合成PDF分析见[收尾清单](docs/local-completion-2026-12-05.md)；依赖安全和analysis-v4证据误判修复见[修复记录](docs/repair-2026-12-05.md)。这些历史记录中的目标部署待办已由12月7日记录更新，原失败证据保留。

本机机械硬盘冷启动L1和Qdrant创建耗时L2的历史限制保留。12月7日目标环境主发布通过基础3×160、完整集成2×154及Qdrant创建137ms的复核，满足原5秒创建目标；最终解析补丁另通过隔离基础3×160、解析专项10×8。本机现行15秒Qdrant请求上限及任务总期限未改变，目标通过不等于本机硬件限制消失。

已有能力（运行范围以进度记录为准）：

- S3.3评测与发布：[20份合成简历/100条JD与人工评测脚本](docs/quality-evaluation.md)、[故障窗口](docs/fault-injection.md)、[本地创建任务性能](docs/performance.md)、[隔离备份恢复](docs/backup-recovery.md)、[依赖安全/许可证审计](docs/dependency-audit.md)、[同源TLS与进程监督](docs/release-operations.md)。目标部署已通过约定工程验收，人工质量指标仍缺失；`/ready`可选检查DB与业务队列，公网入口隐藏该探针。

- [账号与会话](docs/auth.md)：本地账号CLI、Secure/HttpOnly Cookie、CSRF/Origin、生产会话身份及请求限制；[数据生命周期](docs/data-lifecycle.md)：账号简历30天保留、全部业务数据删除并保留账号、停止证据与持久步骤重入。清理须显式启动受监督命令，旧历史不完整/外部状态不明保留待核实。

- [S3.1报告与进度](docs/reports.md)：新任务SAVE意图与报告/终态/收据事务接线；报告查询/分页/重算revision和owner隔离，分析历史/可选版本与语料范围，按seq补读的SSE。响应直接提供结构化简历、证据位置、画像、全部评分/贡献和PARTIAL计数；S3.2已接入会话身份，真实模型报告已完成本机合成PDF页面联调。

- [S2.5确定性评分](docs/scoring.md)：不可变评分政策与任务hash绑定，BigInt有理数计算贡献/覆盖率/上界；硬要求partial/unknown及未完成候选待核实，最多10个eligible；所有候选分数持久化，调权在原候选/判断集上重算且模型调用数0。原S2.4任务保持原图路径，新任务执行12节点图；报告与重算HTTP已由S3.1接入。

- [S2.4分析链路](docs/analysis-workflow.md)：POST /api/v1/analyses冻结授权输入与Outbox；官方Checkpoint恢复业务图、共享抽取缓存、六维合法状态/Rubric映射、冻结候选、逐项证据校验、400唯一要求预算、显式部分失败及真实阶段事件。显式tasks:consume:analysis/analysis:reconcile，正式模型配置不作假模型兜底；当前工程链路已通过真实PackyAPI/百炼合成样本与确定性故障回归，新任务成功/部分成功已有报告，历史任务仍可reportId=null。

- S2.3内部岗位召回链路：[合成语料/技能字典/关键词与RRF](docs/job-recall.md)、[版本化索引及故障恢复](docs/job-index.md)、[冻结候选](docs/candidate-sets.md)。工程测试使用真实PostgreSQL/RabbitMQ/Qdrant及显式合成embedding，不代表真实模型质量；[百炼适配器](docs/embedding.md)已通过真实接口，本机及目标环境100条合成岗位索引成功，[人工Recall@K](docs/recall-evaluation.md)仍待验收。召回经S2.4业务图接入，暂无独立召回HTTP。

- JOB_API_ENABLED显式本地岗位API：草稿与要求编辑、完整权重/硬门槛确认、不可变发布及事务Outbox/真实JobIndexTask，列表和版本详情；缺少匹配embedding配置时真实任务保持待执行，合成消费者不能标READY。
- 正式rubric-v1（AI_DRAFT/PENDING_REVIEW）导入与六维完整等级加载；JD抽取建议经有界模型端口/证据校验且不写回草稿。OpenAI兼容ChatOpenAI适配器已通过PackyAPI真实结构化输出与JD建议验证，缺配置明确不可用。
- NestJS API 与独立 Worker 入口；Worker 当前为空进程，不消费业务任务。
- 显式启用RESUME_API_ENABLED后，PDF/DOCX同步上传并隔离解析，按owner/key/文件SHA-256幂等；本地文件、不可变版本/文本块/解析产物分开保存，引用逐字校验。PDF仅可靠页码，DOCX段落/表格定位；扫描/加密/空文本与资源超限明确失败，不做OCR。
- 简历列表/版本详情及同源OpenAPI；Storage暂存精确补偿与崩溃对账命令。ParsedResume语义抽取在S2.4分析任务执行，上传响应仍只返回文本证据。
- Zod 配置校验、健康检查、统一 HTTP 错误、服务端 requestId 和 JSON 日志。
- PostgreSQL/Prisma 诊断表与迁移、连接池与事务验证。
- 可替换的开发单用户身份；独立 AnalysisTask/JobIndexTask 及共享任务记录模型；冻结输入与 Outbox 同事务写入、按所有者及任务类型隔离的请求幂等。TasksModule保留合成创建入口，TaskApiModule提供真实分析创建及查询/取消。
- Outbox短事务租约领取、confirm/mandatory/return检查、有限次数和总期限内的延迟重发；显式命令配置业务quorum队列/DLX并执行有界发布批次。
- `tasks:consume analysis` / `tasks:consume job-index`保留为合成验证命令；手动ACK、持久收据、租约/心跳和fence保护完成记录，数据库故障不ACK。真实业务使用`tasks:consume:analysis`/`tasks:consume:index`，S3.3提供固定角色监督模板。
- `tasks:consume:graph`显式执行官方合成StateGraph；未知旧执行是否停止时切换恢复thread，确认停止后才复用原thread。NodeArtifact受业务fence保护；真实暂停/恢复子进程验证旧saver迟到写入隔离。JobIndexTask使用合成版本目标验证旧执行不能更新新版本状态。
- 显式启用任务API后可创建分析、按可信owner查询真实阶段/计数并请求取消；消费者或对账器在安全边界提交取消终态。S3.2生产配置要求会话身份，常驻进程监督在S3.3验证。
- `openapi:generate` / `openapi:check`从同一组运行时Zod契约生成并检查[OpenAPI产物](docs/openapi.json)，CI能拒绝缺失或过期的文档；不增加API运行时生成依赖。
- 可恢复失败在事务中安排延迟重试；次数/时间/调用预算跨尝试累计，耗尽或永久失败写FAILED与dead Outbox。非法消息同事务保存脱敏隔离记录和dead事件后才ACK。
- `tasks:reconcile once|watch`扫描过期租约和长期未完成任务，检查执行锁后事务安排恢复，并调用既有Outbox发布器；保留发布失败预算，不抢占持锁执行，不操作Checkpoint。
- RabbitMQ publisher confirm、mandatory return、手动 ACK、重投和重复消息集成测试。
- Qdrant 合成向量 CRUD、维数校验与基础设施持久化验证工具。
- 官方 PostgreSQL Checkpointer：独立数据库/schema、运行与初始化账号、受控 setup；合成子进程强制终止后的续跑与首 Checkpoint 缺失恢复测试。
- Docker Compose统一在resume-studio项目下管理；Langfuse使用observability profile、专属网络和数据卷，业务与观测可分别启停。
- 观测span白名单脱敏、有界导出队列及失败计数；本地Langfuse不可用时合成业务图仍成功。

## 目标流程

PDF/DOCX 文本解析 → 六维画像 → 结构化技能关键词与 Dense Vector 召回 → RRF 融合 → LLM 逐项判断 → 确定性评分 → 最多 Top 10 推荐与持久化报告。

六维包括技术深度、工程能力、业务理解、项目影响力、协作沟通和成长性。模型负责语义判断，普通代码负责计算与排序；证据不足标记为 unknown。

## 技术栈

| 用途 | 当前已接入 | 后续验收 |
|---|---|---|
| 服务与校验 | Node.js 24.22.3、TypeScript 6.0.3、NestJS 12.6.0、Zod 4.6.7；报告/会话/生命周期HTTP、同源OpenAPI及目标环境HTTPS | 多用户与长期负载 |
| 数据与消息 | PostgreSQL 16.15、Prisma 7.10.1、RabbitMQ 4.4.0、Qdrant 1.20.2；事务Outbox、发布/消费/重试、对账、确定性评分/报告与Checkpoint隔离；目标环境隔离恢复 | 全机/跨服务器恢复与容量 |
| AI 工作流与观测 | LangGraph 1.7.5、LangChain core 1.5.1、PostgreSQL Checkpointer 1.1.4、Langfuse SDK 6.1.1/本地服务4.84.0、OTel 2.x、业务分析图、ChatOpenAI 1.8.5；工程回归及PackyAPI/百炼合成样本真实链路 | 人工质量评测、大样本稳定性与真实费用验收 |
| 工程工具 | pnpm 12.x、ESLint、Node test runner、Docker Compose | — |

具体依赖以 package.json 和 pnpm-lock.yaml 为准；候选组合及兼容性边界见[依赖说明](docs/dependency-compatibility.md)。

## 本地运行

准备 Node.js 24.22.3 和 pnpm 12.x（策略见[包管理器版本策略](docs/deployment.md#包管理器版本策略)）。在仓库根目录执行（PowerShell）：

```powershell
pnpm install --frozen-lockfile
pnpm run infra:init
pnpm run db:generate
if (-not (Test-Path -LiteralPath .env)) { Copy-Item -LiteralPath .env.example -Destination .env }
pnpm run build
pnpm run start:api
```

访问 [健康检查](http://127.0.0.1:3000/health)。`start:worker` 仅用于空进程启动与退出检查。处理业务任务请按下表选择角色，先按[本地部署](docs/deployment.md)准备服务和拓扑，分析和索引角色还需相应的模型配置。

| 用途 | 本地命令 | 发布监督角色 |
|---|---|---|
| 接收 HTTP 请求 | `pnpm run start:api` | `api` |
| 发布待发消息（一个有界批次） | `pnpm run outbox:publish` | `publisher` |
| 领取消费分析任务 | `pnpm run tasks:consume:analysis` | `analysis` |
| 领取消费岗位索引任务 | `pnpm run tasks:consume:index` | `index` |
| 扫描并恢复分析、索引任务 | `pnpm run analysis:reconcile reconcile-watch`、`pnpm run index:reconcile reconcile-watch` | `analysis-reconciler`、`index-reconciler` |
| 执行保留和删除作业 | `pnpm run data:cleanup watch` | `lifecycle` |

本地业务联调时，先创建对应任务，再运行发布器和该类型的消费者。分析消费者完成会话时输出 `ANALYSIS_CONSUMER_FINISHED`，索引消费者输出 `INDEX_CONSUMER_FINISHED`；核对 `received` 和 `acknowledged`。发布环境由监督脚本重复启动有界进程。无模型凭证时，可用[集成测试](docs/testing.md)中的 `consumer.test.ts` 验证合成消息领取与 ACK。

这条最小启动路径无需启动数据库或消息队列：infra:init 只生成本地配置，db:generate 只生成 Prisma 客户端。健康检查仅表示 API 可响应，不表示外部依赖就绪。完整基础设施启动见[本地部署](docs/deployment.md)；当前 Compose 只用于本地开发。

## 检查与测试

```powershell
pnpm run typecheck
pnpm run lint
pnpm test
pnpm run openapi:check
# 完成基础设施、Checkpoint初始化及本地Langfuse部署后执行：
pnpm run test:integration
```

覆盖范围与限制见[测试文档](docs/testing.md)。真实集成测试不以服务不可用为理由自动跳过。

维护者授权的Windows原生Qdrant可通过[对照配置](docs/deployment.md#原生qdrant回归对照)运行同一套集成测试；默认命令仍使用项目Docker实例，两套结果分别记录，原生实例通过不代表Docker存储性能问题已修复。

业务三服务使用 `pnpm run infra:up` / `pnpm run infra:stop`，Langfuse六服务使用 `pnpm run observability:up` / `pnpm run observability:stop`。两组属于同一Compose项目，各自使用明确的服务列表；初始化、凭证位置和卷迁移说明见[部署文档](docs/deployment.md#s13-本地-langfuse-与独立启停)。

## 文档

| 文档 | 内容 |
|---|---|
| [AGENTS.md](AGENTS.md) | 工程约定，AI 与人工开发都必须遵守 |
| [CONTRIBUTING.md](CONTRIBUTING.md) | 分支、提交与验收流程 |
| [开发计划](docs/development-roadmap.md) | 阶段、任务拆分、验收标准、待决策事项 |
| [开发进度](docs/progress.md) | 已完成工作与验证记录 |
| [业务需求](docs/requirements.md) | 目标行为与验收 |
| [技术架构](docs/architecture.md) / [选型 ADR](docs/decisions/0001-tech-stack.md) | 模块、工作流、一致性与评分设计 |
| [接口契约规范](docs/api-contract.md) | 前后端共同遵守的接口约定 |
| [HTTP API](docs/api.md) | 已实现的接口 |
| [本地部署](docs/deployment.md) | 环境、镜像、初始化与联调 |
| [测试与验证](docs/testing.md) | 测试命令、覆盖与边界 |
| [依赖说明](docs/dependency-compatibility.md) | 版本与兼容约束 |
| [质量评测](docs/quality-evaluation.md) / [本地性能](docs/performance.md) | 数据、人工标注、指标计算及实测边界 |
| [故障注入](docs/fault-injection.md) / [备份恢复](docs/backup-recovery.md) | 故障窗口、隔离恢复与回滚 |
| [依赖审计](docs/dependency-audit.md) / [发布运维](docs/release-operations.md) | 安全修复、许可证、TLS与进程监督 |
| [前端恢复交接](docs/handoff-frontend-s33.md) | 契约、会话/生命周期、已知问题与延后项 |
| [第三方设计参考](docs/reference-research.md) | Elpis 源码研究 |

## 来源与许可

业务设计参考 [Elpis](https://github.com/fsiaonma/elpis) 与 [Elpis Demo](https://github.com/fsiaonma/elpis-demo) 中的模块拆分、rubric 和证据化评分思想。项目不依赖 Elpis，也不复制其运行时或整套 rubric；静态源码分析的固定提交与边界保留在参考文档中。

各依赖遵循其自身许可证。本仓库尚未选定项目许可证，公开可见不代表授予额外使用许可。
