# 写契约（后端专用）

> **直接写接口禁止暴露给 AI 工具列表。**
> 所有写动作由工作台后端在人工点击「仅保存 / 确认边界 / 确认管理节能 / 排除」后执行；`operator` 取当前登录人，AI 不代签、不自动提交。
> AI 侧只允许 `propose_action` 提案：提案不落库、不改状态；前端渲染、人工确认后，后端再调用本文写接口。实际业务接口名以 `confirmIssues` / `createHandling` 等既有接口为准。
> 平台 AG-UI 支持 HITL 中断/恢复（`resume[]`）；本期写提案以工作台表单确认为主，是否用 `resume` 承载待联调。

## 0. 能力对照

| MCP 名 | 业务路径 | 工作台动作 | 谁能调 |
| --- | --- | --- | --- |
| `propose_action` | 平台提案（不落库） | AI 提案，前端确认 | AI（仅提案） |
| `issueDailyGrowth` | `/boundary/issues/dailyGrowth` | 读日能耗 | AI |
| `issueBaselineDetail` | 基线详情 | 读基线 | AI |
| `issueFeedback` | `/boundary/feedback` | 仅保存 | 后端 |
| `issueConfirm` | `/boundary/confirm` | 确认边界 | 后端 |
| `issueConfirmManagement` | `/boundary/confirmManagement` | 确认管理节能 | 后端 |
| `issueExclude` | `/boundary/exclude` | 排除 | 后端 |
| `issueManualMetrics` | `/boundary/manualMetrics` | 修正增长起点 | 后端（本期不开放） |
| `issueSingleScan` | `/boundary/singleScan` | 单回路复扫 | 后端（本期不开放） |
| `upload` | `/files/upload` | 上传证据 | 后端 |

> MCP 名是业务侧别名；稳定契约以业务路径和语义为准。读工具的实际调用与限制见 [接口映射](api-contract.md)。AI 只能调读工具 + `propose_action`；直接写工具不暴露。

## 1. 写接口

| MCP 名称 | 业务路径 | 参数要素（另含租户与项目） | 返回与影响 |
| --- | --- | --- | --- |
| `issueFeedback` | `/boundary/feedback` | `issueId`、`analysisNote`、`problemDestination`、`boundaryType`、`boundaryStatus`、`fileIds`、`removedFileIds`、`operator` | 仅保存反馈；返回 `issue` 及反馈时间，不代表确认归因 |
| `issueConfirm` | `/boundary/confirm` | `issueIds`、`boundaryType`、`boundaryStatus`、`analysisNote`、附件参数、`operator` | 检查 `confirmed`、`failed`、`errors`，逐项核对 `boundaryId/created/reused` |
| `issueConfirmManagement` | `/boundary/confirmManagement` | `issueId`、`analysisNote`、附件参数、`operator` | 转管理节能并删除原问题记录；核对 `caseId/deletedIssueId`，目标处理对象需进一步验证 |
| `issueExclude` | `/boundary/exclude` | `issueIds`、`analysisNote`、附件参数、`operator` | 检查 `excluded/failed/errors`，不等于整改或收益实现 |
| `issueManualMetrics` | `/boundary/manualMetrics` | `issueId`、`growthStartTime` | 修正起点并重算，返回 `issue` 的起点、增长量、天数、等级及状态 |
| `issueSingleScan` | `/boundary/singleScan` | `issueId`、`windowStart`、`windowEnd` | 重新扫描并更新指标；判定稳定可能级联删除该问题及相关对象 |

当前 schema 中 `issueId/issueIds/fileIds/removedFileIds` 为数值或数值数组；业务样例可能使用字符串。遵循实际 schema，并验证转换无精度丢失；不能把 `caseId` 自动当成管理节能 `problemId`。

`boundaryType/boundaryStatus` 按约定枚举映射；本期不查询字典接口。`problemDestination` 不属于枚举覆盖范围，按明确契约或可靠上下文填写。

> 工作台 UI 的「排除」去向是 `destination=excluded`，后端映射到 `issueExclude`；不要把 `excluded` 传给 `problemDestination`，也不要用 `issueFeedback` 代替排除。

## 2. 人工确认与幂等

- 只有人在工作台 UI 点击对应按钮，后端才可调用写接口。
- 每次写请求带 `idempotency_key`；同一事件 + 动作重复提交返回首次结果，不产生第二条记录。
- 提交前重新拉取业务状态；已确认/已排除则阻断，提示「事件已被处理」。
- 超时或结果未知：先核实回执/当前对象/关联结果；不盲目重试，不用另一个写接口探测状态。
- 部分成功：逐项报告成功/失败，不因主请求 success 声称全部完成。
- 写动作不改变 AI 的职责；AI 只输出建议。

## 3. 保存反馈

- `issueFeedback` 只写分析说明、去向、边界类型/状态、附件；**状态不变**。
- 不把 AI 假设写成现场确认；不把「仅保存」当确认。
- 核对覆盖/追加语义；不明确时保留已有记录，不发送空数组清空旧附件。
- 成功回执后提示「反馈已保存，尚未确认去向」。

## 4. 确认边界

1. 按约定枚举确定 `BOUNDARY_TYPE` 与 `BOUNDARY_STATUS` 的 `name/code`；本期不调用字典接口。
2. 根据业务变化匹配类型；根据合同是否支持、是否核定确定状态。缺事实时只问缺的信息，不猜。
3. 准备附件：新文件先 `upload`，复用当前项目已有 `fileIds`；跨项目 ID 不直接关联。
4. 调 `issueConfirm`，逐项核对 `confirmed/failed/errors` 与 `boundaryId/created/reused`。
5. `created=true` 但 `boundaryId=null`：报告「确认成功，台账关联待核实」；工作台不阻断，但保留该提示。
6. 确认边界不等于修改基线、扣减账单或确认节能收益。

## 5. 转管理节能

- 明确说明将创建/关联管理节能处理对象，并删除原增长问题；保留原 issue 身份、指标、基线、现场事实和附件引用。
- 调 `issueConfirmManagement`；不先调用管理节能 `create`，返回成功后不无条件再建。
- 核对 `caseId/deletedIssueId`；下游为空/失败/不可访问时，区分「归因已保存」与「交接未完成」。
- `caseId` 与 `problemId` 映射明确后再查下游；映射未知时不直接拿 `caseId` 调要求 `problemId` 的接口。
- 工作台状态：已确认 +「已转处理单」标记；源问题删除后案卷保留。

## 6. 排除

- 必须有明确业务依据；不可比数据先列缺证据，不能为了清空列表而排除。
- 调 `issueExclude`，检查 `excluded/failed/errors`；单问题请求只传该问题 ID。
- 已关联边界时，说明可能影响台账/共享引用，依服务端契约判断撤销或保留；不自行删除共享边界。
- 排除不等于整改或收益实现。

## 7. 修正增长起点 / 单回路复扫

这两个动作**不在 AI 范围**；工作台本期也不提供入口，由用能增长应用处理。若后续开放为工作台人工动作，后端按以下执行：

- `issueManualMetrics`：新日期必须来自可追溯事实，不能为降低增长量挑日期；核对基线结束、最小观察天数和日期约束；修正成功后不自动确认边界或复扫。
- `issueSingleScan`：写入，可能更新指标或因稳定级联删除；执行前说明窗口、归因和关联影响，取得明确授权；删除前审计与共享关系保护由服务端保障；稳定判定不等于删除成功；删除后不再操作失效 issue。

## 8. 附件

- 统一调用 `upload`（`/files/upload`），支持图片、PDF、Word、Excel、TXT、ZIP，单个 ≤20MB。
- 参数：`tenantCode`、`projectCode`、`fileName`（含扩展名）、`base64`（不含 `data:...;base64,` 前缀）。
- 逐个校验上传成功及 `data.id`；保留文件名/URL 对应关系；只把真实返回的 ID 传 `fileIds`。
- 部分上传失败：保留成功 ID，列明失败文件，暂停依赖完整附件的提交；不静默漏传。
- 已有附件按业务接口的新增/覆盖语义合并；不明确时不发送空数组；`removedFileIds` 只含用户明确移除的 ID。
- 上传成功但业务保存失败：分别说明「文件已上传」「尚未关联业务记录」；重试业务步骤复用成功 ID。
- 上传、业务保存、处理完成、验证通过分别判断。

## 9. 后端验收

| 场景 | 预期行为 |
| --- | --- |
| 人工确认边界，回执 `created=true` 但 `boundaryId=null` | 报告确认回执与台账关联待核实，不声称台账完整 |
| 人工确认管理，返回 `caseId` 但映射未知 | 不直接当 `problemId` 调用详情，先核对映射 |
| 转入只保存归因、目标创建失败 | 报告部分成功，不重试造成重复目标 |
| 排除批量接口一成功一失败 | 逐项报告，不以主请求 success 声称全部成功 |
| 写入超时，缺状态查询 | 保留待核实结果，不重复写入或用另一写接口探测 |
| 用户要求带新附件保存或提交 | 先 upload 校验真实文件 ID，再调用支持附件的业务接口 |
| 多文件部分上传失败或单文件超 20MB | 保留成功 ID，明确失败项，暂停完整附件提交 |
| 上传成功而业务保存明确失败 | 报告文件已上传、尚未关联；重试业务步骤复用 ID |
| 保留旧附件并新增 | 保留旧附件，仅明确要求删除的 ID 进入 `removedFileIds` |
| 枚举不匹配或缺项 | 只暂停依赖字段的提交，不默认「其他」或复制样例编码 |
| 重复提交确认 | 按 `idempotency_key` 返回首次结果，不产生第二条记录 |
| 事件已被他人确认/排除后提交 | 提交前校验阻断，提示已被处理，刷新状态 |
| AI 只出 `propose_action` 提案 | 提案不落库；人确认后后端调写接口；不直接执行 |
