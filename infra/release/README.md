# 单机发布

生产域名 `resume.minganx.top`，入口和证书由1Panel管理，应用监听回环3000，前端代理监听回环18082。
基础设施使用独立`resume-studio`项目，业务数据不迁移自开发机；共享Langfuse只使用独立项目密钥。

## 服务器文件

- `/opt/resume-studio/releases/<git-sha>/`：不可变源码和部署配置。
- `/srv/resume-studio/releases/<frontend-sha>/dist/`：前端生产产物。
- `/etc/resume-studio/`：管理员初始化配置、应用配置、模型配置和首个账号凭证；不能打包或提交Git。
- `/srv/resume-studio/storage/`：原文件、staging与归属标记。
- `/opt/resume-studio/release.json`、`previous-release.json`：当前和上次发布身份。
- `/opt/resume-studio/evidence/`：部署验证记录，可能含合成业务标识及运维信息，只供管理员读取。
- `/opt/resume-studio/staged-backend.json`：CD拉取前写入的后端SHA/digest，保护待发布镜像。
- `/opt/resume-studio/image_retention.py`、`image-retention.json`：发布后清理入口与最近一次清理结果；历史报告在`evidence/image-retention/`。

## 发布步骤

2026-12-08新增稳定分支自动发布：后端master运行Backend release，前端main运行Frontend release；完整CI通过后才构建/传递产物并在production环境自动激活，验证失败恢复原应用版本。受限SSH身份、跨仓库锁、迁移门禁和证据见[CI/CD](../../docs/ci-cd.md)。下面保留管理员发布与带迁移版本的操作入口。

1. 在阶段分支运行检查并推送，经审查合入稳定分支。后端工作流构建Linux镜像，运行基础测试和Trivy检查，通过后推送GHCR；随后部署job只发布当前稳定分支的固定版本。
2. 明确选择成功工作流的完整Git SHA和镜像digest；暂存对应后端/前端源码、生产前端产物并校验hash。使用临时GHCR登录拉取镜像后退出，运行中不需要仓库凭证。
3. 在服务器生成候选JSON，仅包含`backend`、`frontend`（40位SHA）和`image`（固定digest）。应用配置和模型预算独立保存在受限目录，不随发布覆盖。
4. 首次发布由管理流程执行基础设施provision、Prisma迁移、Checkpoint与队列setup、账号/规则初始化及目标环境验收。应用容器不持有管理员凭证或Docker socket；初始化/测试临时容器在验收后删除。
5. 使用`python3 /opt/resume-studio/manage.py activate --candidate <候选JSON>`。脚本核对镜像revision、暂存目录及Compose，启动明确服务列表并检查API就绪。已有版本时失败自动回到原应用版本，数据库迁移和卷不回退。
6. 验证域名登录、CSRF、文件上传、索引、分析/SSE/报告与静态缓存。`/ready`仅内部可见。记录发布与检查结果后才视为上线成功。

`python3 /opt/resume-studio/manage.py rollback`回到记录的上一兼容发布。执行前确认数据库迁移向后兼容；新版本已有业务写入时不得恢复旧库覆盖。发布管理器不进行破坏性数据迁移，不执行`down`、`remove-orphans`或卷清理。

`resume-studio.service`在开机后重新启动记录的版本，单进程仍由既有监督入口和有界重启策略管理。`systemctl restart resume-studio`只重新核对并启动当前版本，不重置业务任务。

## 运维边界

- 发布成功后自动清理仅属本项目、创建至少24小时的未引用旧镜像，保护当前/上一/待发布版本及全部容器引用；无法核验时跳过，清理失败不回滚发布。手工执行`python3 /opt/resume-studio/image_retention.py`仅预览，具体归属和竞态检查见[CI/CD](../../docs/ci-cd.md#发布后镜像保留)。不清理GHCR、数据卷、缓存或源码/前端目录。

- 新账号需要创建账号、导入自己的Rubric/评分策略，并给该owner配置publisher及两类reconciler；单账号配置不会自动覆盖新账号。
- 已导入Rubric仍是`AI_DRAFT/PENDING_REVIEW`，合成样例与工程验收不代表真实招聘准确性或人工质量验收。
- 共享Langfuse与知识库共用服务资源、故障域；项目/密钥提供逻辑隔离，不声称物理隔离。
- Trivy例外在`trivy-exceptions.yaml`，有明确路径和到期时间；扫描只拦截配置范围内的高危/严重已修复问题，不能表述为所有组件零漏洞。
- 当前镜像内Compose实际为5.8.0；调查时官方最新5.8.1同样依赖x/net0.60.0。后续更新时须移除过期例外并重新验证归属代理。
- 备份恢复脚本验证业务库、Checkpoint、文件和RabbitMQ定义；definitions不包含消息。全机断电、外部模型服务中断、长期负载与人工质量另行验收。
