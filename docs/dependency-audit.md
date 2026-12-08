# S3.3-T6依赖漏洞与许可证审计

## 2026-12-05 收尾许可证清单

在本轮已修复且冻结安装通过的锁文件上运行`pnpm licenses list --json`：后端395个包名、前端354个包名，未出现UNKNOWN/UNLICENSED条目。后端去除本机路径的[名称/版本/许可证清单](research/licenses-2026-12-05.json)包含锁文件SHA-256；前端同名文件保存在前端仓库。后端elkjs为EPL-2.0、jszip为MIT或GPL-3.0-or-later双授权条目，duck为BSD；按实际分发保留许可证材料，不把清单盘点当作发布法律审查结论。

没有再次修改依赖或锁文件，沿用本轮修复后的npm零告警/冻结安装证据。镜像OS扫描与固定基础镜像构建仍需独立验证，不能用npm结果代替；本机Docker Hub摘要查询已遇连接超时，具体收尾结果见progress。

## 2026-12-05定向修复

维护者在本机验收后明确授权修复。后端将cross-spawn 7.0.6定向覆盖为7.1.1、minimatch 11.0.9覆盖为11.0.10；前端同时修复这两项及js-yaml 4.2.0→4.3.2，并将js-beautify 2.0.3的glob依赖定向覆盖到14.0.6、editorconfig 3.0.2的minimatch依赖定向覆盖到11.0.10。glob带入path-scurry 3.0.3；其余直接依赖保持原版本。

选用精确覆盖而非批量升级直接依赖，是因为当前Vue测试工具和OpenAPI生成器的官方最新版本仍使用受影响范围；升级整个工具栈无法更小范围解决这些告警。两个跨主版本覆盖只限定已核对的父依赖，不把glob/minimatch对全仓任意版本做替换。维护成本是保留覆盖及相应兼容性回归，上游吸收修复后应重新评估。

官方registry元数据固定在[版本核对](research/security-dependencies-2026-12-05.json)。cross-spawn 7.1.1要求Node>=8，minimatch 11.0.10要求20或>=22，glob 14.0.6及path-scurry 3.0.3要求18/20/>=22，均兼容本项目Node24.22.3；js-yaml没有声明engines。上述包没有peer约束、未标deprecated；cross-spawn/js-yaml为MIT，minimatch/glob/path-scurry为BlueOak-1.0.0。核对了对应官方发布包的README；网络读取GitHub raw失败后使用registry发布包文档，没有以第三方摘要代替。

前端实际调用依赖glob的globSync/hasMagic，以及editorconfig内部的Minimatch/escape。专项用带空格、花括号、方括号和井号的目录验证glob列表/ignore、EditorConfig同步/异步匹配、HTML格式化和js-beautify CLI按配置修改合成文件，全部通过。首次辅助脚本把inline span预期成块级格式，显式配置inline=[]后通过；没有修改已有产品测试。

两仓库锁文件均由pnpm生成，随后冻结安装通过，保留engine-strict和strict-peer-dependencies。两仓库重新`pnpm audit --json`均退出0、所有等级0；该结果只表示本次registry已知npm公告，不能覆盖目标镜像OS漏洞、未公开问题或模型质量。完整回归以progress中的本轮收尾记录为准，不能单凭安装和audit零告警宣布阶段完成。

## 2026-12-05本机验收复核：未通过

在后端提交`ab7054c`、前端提交`d5fbaea`的既有锁文件上重新执行`pnpm audit --json`。后端退出1，登记1 critical、2 high、0 moderate、1 low；前端退出1，登记1 critical、5 high、4 moderate、1 low。计数为各仓库的公告登记数，两个仓库包含重复公告，不能相加作为不同漏洞总数。2026-11-28的零告警只代表当时的结果。

| 已安装版本 | 仓库及来源 | 本次登记 | 公告修复线 |
|---|---|---|---|
| cross-spawn 7.0.6 | 后端ESLint、Prisma开发工具；前端ESLint、OpenAPI生成工具 | 1 critical、2 high，Windows命令/参数注入 | 7.1.1覆盖本次三项公告 |
| minimatch 11.0.9 | 两仓库ESLint/TypeScript ESLint链路 | 各1 low，缓存键处理问题 | 11.0.10 |
| js-yaml 4.2.0 | 前端OpenAPI生成工具的引用解析器 | 3 high，特制YAML的CPU消耗 | 4.3.2覆盖本次三项公告 |
| minimatch 10.2.6 | 前端Vue测试工具的格式化/文件匹配链路 | 2 moderate，模式放大及转义问题 | 公告给出11.0.1、11.0.8；跨主版本须评估兼容性 |
| glob 13.0.7 | 前端Vue测试工具的js-beautify链路 | 2 moderate，ignore模式资源限制与路径处理 | 14.0.6；跨主版本须评估兼容性 |

cross-spawn公告为GHSA-ghv9-86vm-4v8m、GHSA-m6qr-m48x-3xhh、GHSA-w3gc-668g-rf8f，已通过GitHub官方Advisories API复核级别、影响范围和修复线；该组公告分别于2026-12-01、2026-12-04（UTC）发布。js-yaml的GHSA-2883-xcg3-v3hh同样复核了4.3.2修复线。其余完整公告与依赖路径保存在本地忽略目录`data/acceptance-20261205`的两份audit日志及`advisory-provenance.json`中。

本次确认了受影响包存在，未实施利用，也未证明HTTP接口可触发这些问题。相关路径主要属于开发/生成/测试工具；后端Dockerfile目前将完整安装目录复制到运行镜像，不能仅凭devDependencies标签排除分发影响。前端生产静态产物检查与npm依赖审计是不同检查，前者通过不消除后者的告警。

本轮依赖声明和锁文件未改动。S3.3-T6保持未通过：后续须核对修复版本的官方元数据、engines/peers和兼容性，定向调整依赖、同步锁文件、冻结安装并重新执行受影响回归；或者由维护者记录明确的风险接受理由。本次没有接受未修复高危/critical，也未运行audit fix批量升级。许可证清单沿用下文2026-11-28记录，未作为本轮重新盘点的结果。

## 2026-11-28历史审计范围

2026-11-28以提交锁文件和本机pnpm12.23.0为输入，执行`pnpm audit --json`与`pnpm licenses list --json`。前者查询当前registry公告，后者盘点已安装包；没有使用忽略列表或audit fix批量升级。原始带本机路径的报告只保存在data/s33-audit.json、data/s33-licenses.json。

## 漏洞与处置

首轮退出1：0 critical、5 high、4 moderate。8条关联undici7.29.1，1条关联effect3.20.0；不是9个不同包。Qdrant/OpenAI/LangSmith链路带入undici，Prisma配置链路带入effect。

| 包 | 公告 | 处置 |
|---|---|---|
| undici7.29.1 | GHSA-4qv8-2p9j-2685、GHSA-f72v-6w45-q472、GHSA-xjj6-f33q-929c、GHSA-4w7w-5xrc-9h26、GHSA-2m5v-pch6-74hx、GHSA-qrxm-fqhp-jwvm、GHSA-9fm3-97px-rjf6、GHSA-55wc-3pg8-jfw6 | 定向覆盖到公告修复线7.30.1，保持同一主版本 |
| effect3.20.0 | GHSA-7589-6fvf-x4pw，Schema.TemplateLiteral ReDoS | 定向覆盖到公告修复线3.22.1 |

用途保持原HTTP和Prisma配置依赖，不增加框架。选择两个精确transitive override的原因是直接升级LangChain/Prisma会改变更多已验证接口；代价是维护覆盖与重新运行兼容性回归。未降低strict-peer-dependencies，没有忽略漏洞或将高危项直接标接受。宿主Node内置fetch的HTTP实现不由pnpm override替换，Node镜像/系统组件需独立跟踪安全更新。

已向官方npm registry核对指定版本：undici7.30.1声明Node>=20.18.1、MIT、无peer；effect3.22.1声明MIT、无engines/peer，未标记deprecated，registry更新时间2026-11-27。Node24.22.3满足undici声明；无engines不是任意平台兼容承诺。锁文件由`pnpm install --lockfile-only`显式生成，再以`--frozen-lockfile`安装，不手改解析结果。安装/新审计和回归的最终结果见[进度](progress.md)，不以版本号存在代替测试通过。

## 许可证盘点

首轮清单395个包名条目（可能包含多个版本），与audit依赖图441条的口径不同。分组：MIT289、Apache-2.0 49、ISC29、BSD-2-Clause11、BSD-3-Clause6、BlueOak-1.0.0 3、Unlicense2、0BSD1，以及下列特殊声明。没有UNKNOWN/UNLICENSED分组；这仅反映元数据，不保证全部传递内容已法律审核。

| 特殊声明 | 已核对的包与处理 |
|---|---|
| BSD | duck0.1.12的发布包LICENSE实际为两条保留声明条件；保留原文件，记录为BSD两条款来源，不改包元数据 |
| EPL-2.0 | elkjs0.11.1，经Prisma→@prisma/studio-core带入。已阅读发布包LICENSE.md；保留许可/归属说明，并在分发包含该包的镜像时附对应源码来源与许可。没有修改elkjs源码，不将其归入MIT |
| MIT OR GPL-3.0-or-later | jszip3.10.2的LICENSE.markdown明确提供MIT或GPL选择；本项目按MIT选项使用，保留完整随包声明 |
| MIT and ISC / MIT AND Zlib | @visx/vendor4.0.0-alpha.0、pako1.0.11，分别保留组合许可，不把AND当OR |

Dockerfile保留已安装包的LICENSE/NOTICE与版本信息；当前包含开发依赖，所以不能把Prisma Studio的EPL包排除出镜像盘点。正式镜像分发前须随发行记录保存锁文件、许可证清单、原许可证/NOTICE和elkjs精确版本源码来源，不移除相应文件。运行镜像最小化需另行验证，不在本审计中删依赖换取更少告警。

elkjs0.11.1发布包的官方registry gitHead为572e73323791d05f09b0815ff639af2b67f202ab，源码入口为https://github.com/kieler/elkjs/tree/572e73323791d05f09b0815ff639af2b67f202ab；发布包为https://registry.npmjs.org/elkjs/-/elkjs-0.11.1.tgz，integrity=sha512-zxxR9k+rx5ktMwT/FwyLdPCrq7xN6e4VGGHH8hA01vVYKjTFik7nHOxBnAYtrgYUB1RpAiLvA1/U2YraWxyKKg==。发行时保留这些来源与随包EPL文本，并按许可证提供对应源码；目前没有向第三方发布镜像。

## 后续升级规则

每次发布重新运行audit与许可证盘点，对新高危/critical明确修复或由维护者记录接受理由；本轮没有授权接受未修复高危。上游吸收修复后检查是否可删除override，再重新生成锁文件、冻结安装、基础/真实服务回归和模型HTTP桩。声明补丁仍需随上游版本检查。Node/Docker/nginx与基础设施镜像的OS/CVE扫描、真实模型供应链和新机冷安装不由pnpm audit覆盖，目标环境验证保留在发布清单中。
