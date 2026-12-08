# 稳定分支CI/CD

范围：S3.3-T10，2026-12-08维护者授权先合并稳定分支并补齐CI/CD。后端稳定分支沿用master，前端为main；压测、人工质量评测及既有未验收项继续保留。流水线工程检查不代替这些验收。

## 工作流

- develop、feature分支及面向develop/master的PR运行Code and contracts：冻结安装、类型、Lint、基础测试、OpenAPI及Python发布安全测试，测试数量以对应工作流结果为准。
- master推送或在master手动运行Backend release：先复用完整检查，再构建带完整提交标签的Linux镜像、运行镜像内基础测试和Trivy扫描，通过后推送固定digest到GHCR，最后部署。其他分支不能进入生产发布。
- 前端main推送或手动运行Frontend release：复用类型、Lint、单元/组件/契约、构建、产物审计及UI E2E，保存本次检查后的dist artifact；独立部署job下载同一工作流产物并部署，部署job不重新安装依赖或构建。
- 每仓库发布工作流串行，cancel-in-progress=false；服务器额外使用同一个deploy.lock串行前后端激活，在锁内读取当前组合版本，只替换当前组件，避免覆盖另一个仓库刚发布的版本。

前端artifact动作固定为官方upload-artifact v7.0.2（cf430e030ddbb5b0abf93d22962f4752f3646cd9）与download-artifact v8.0.2（9000827ccba6bdab643e8b6fd33ac0654aef8333）；版本及提交于本次通过官方GitHub API核对。已有checkout、setup-node与pnpm动作继续固定原提交。

## 生产身份

两仓库分别使用production环境，仅允许各自稳定分支。环境保存DEPLOY_SSH_KEY、DEPLOY_SSH_KNOWN_HOSTS；仓库变量DEPLOY_SSH_HOST与DEPLOY_SSH_USER只存服务器地址和resume-deploy账号。密钥不进入Git、构建产物或工作流输出。

服务器resume-deploy不加入Docker组，使用两把独立SSH key；每把key强制执行指定组件的root管理脚本，并禁止shell、转发和PTY。sudo只允许`/usr/local/libexec/resume-studio-cd backend`或`frontend`两个固定命令。部署客户端严格核对预先验证的SSH host key，不在CI临时信任ssh-keyscan结果。

后端拉镜像使用本次部署job的临时GITHUB_TOKEN，经SSH标准输入交给管理器；Docker登录配置只存在本次临时目录，拉取后登出并清理。应用配置、模型密钥、账号和数据库管理员凭证不进入GitHub。

## 激活与回退

服务端只从固定官方仓库的当前稳定分支获取源码，并核对请求SHA；较旧流水线不能覆盖较新稳定提交。源码和前端产物按完整SHA暂存，拒绝替换已存在但身份或hash不一致的目录；tar路径穿越、链接、特殊文件、重复成员及超限展开均拒绝。

后端镜像必须来自本项目GHCR、指定digest，且revision标签匹配SHA。数据库迁移文件集与内容必须与当前发布一致，仅比较时统一CRLF/LF以兼容首次从Windows暂存的源码，不改写原文件；任何新增/删除/其他内容变化会在激活前拒绝，需按已有管理流程审查、应用兼容迁移并发布，不能由CD自动执行破坏性迁移或回退数据库。前后端破坏性接口变更仍须按接口契约约定发布顺序。

发布管理器检查内部API ready、内层及公网首页与候选index.html的hash、公开API健康；失败恢复原应用版本，保留数据与迁移。相同组合版本重试只核对健康，不覆盖previous-release。跨版本后端回滚仍需兼容性核验，不能由自动恢复逻辑推断已完成灾备验收。

服务器入口：`/usr/local/libexec/resume-studio-cd`、`/opt/resume-studio/manage.py`；成功证据写入`/opt/resume-studio/evidence/cd/`。管理脚本由管理员审查安装，后续改动需同步安装，工作流凭证不能自行修改管理入口。运行角色与数据归属约束见[发布手册](../infra/release/README.md)。

## 发布后镜像保留

S3.3-T11：后端或前端发布成功、健康检查及当前/上一版本记录写入完成后，在同一个deploy.lock内执行image_retention.py；同版本健康重试也可执行，部署失败不执行清理。不是定时清理，超过年龄的镜像在下次成功发布时再评估。

仅评估准确仓库`ghcr.io/mingan-x/resume-studio-backend`的镜像：必须有固定digest、完整revision标签及本项目暂存Compose源码。当前API还必须匹配Compose项目/服务、源码配置路径、环境文件、镜像和健康状态。保护release.json、previous-release.json及可选staged-backend.json中的镜像，以及所有项目运行中和已停止容器引用的镜像；缺少或矛盾的记录、保护镜像尚未拉取、无法核验归属时跳过，不推断可删除。

CD在拉取前记录待发布后端SHA/digest；暂存、激活和清理使用同一把锁。仅选择创建至少24小时且未受保护的镜像；无引用名称的dangling镜像、被其他仓库共同标记的镜像及无法证明归属的镜像保留。精确删除前再次核对发布信息、Compose归属、镜像引用及容器引用，以不带force的`docker image rm <完整ID>`删除，每次最多20个，整轮Docker操作受120秒预算限制。

清理失败只记录警告，不将健康发布改为失败；结果保存到`/opt/resume-studio/image-retention.json`及`evidence/image-retention/`。执行`python3 /opt/resume-studio/image_retention.py`仅生成只读候选清单。没有全局prune，不清理其他项目、数据卷、构建缓存、GHCR、源码/前端产物目录或业务数据。

## 验证

发布测试覆盖非法路径/链接/重复成员、展开限制、SHA与checksum、前端不可变产物、数据库迁移变化、旧流水线拒绝、失败恢复原版本及同版本幂等。使用临时目录及模拟Docker/网络，不连接生产数据库。真实流水线与服务器结果在[进度](progress.md)追加，不能把配置存在写成部署已通过。
