# 接口映射

以下名称对应当前可识别的 MCP 能力；实际调用前核对注册名称与 schema。增长业务工具使用 `dto` 包装参数并传当前 `tenantCode/projectCode`；上传使用 `uploadDTO`，字典查询按实际 schema 包装参数。日期格式、字段必填性及枚举以明确契约为准，不猜服务地址或 HTTP 方法。

## 只读查询

| MCP 名称 | 业务路径 | 参数要素 | 关键输出 |
|---|---|---|---|
| `issueDailyGrowth` | `/boundary/issues/dailyGrowth` | `issueId`、`startDate`、`endDate` | `windowStart/windowEnd`、`scanWindowStart/scanWindowEnd`、`growthStartTime`、顶层增长指标、`details`、`summary` |
| `issueBaselineDetail` | 基线详情，实际路由由 MCP 封装 | `issueId` | `baselineVersion`、回路、能源、`sampleCount`、`qualityFlag/qualityFlagLabel`、`yearlyCoverage`、`longestMissingDays` |

基线详情的路由描述存在双斜线差异，使用注册 MCP，不自行拼装或修正 HTTP 路径。仅取得基线质量不代表取得全部冻结日数据、起止日期或历史版本。

## 边界字典查询

使用 `/common/dict/options` 对应的已注册字典查询工具，按业务路径和描述识别，不编造 MCP 函数名。一次传入 `dicCodes: ["BOUNDARY_TYPE", "BOUNDARY_STATUS"]`，参数包装以实际 schema 为准。

返回列表按 `dicCode` 分组：`BOUNDARY_TYPE` 对应 `boundaryType`，`BOUNDARY_STATUS` 对应 `boundaryStatus`。向用户展示 `name`，提交对应 `code`；保留编码的原始值，不依赖返回顺序、不固化样例编码。字典只定义可选值，不证明某个问题已满足合同或核定条件。

## 业务写入

| MCP 名称 | 业务路径 | 参数要素（另含租户与项目） | 返回与影响 |
|---|---|---|---|
| `issueFeedback` | `/boundary/feedback` | `issueId`、`analysisNote`、`problemDestination`、`boundaryType`、`boundaryStatus`、`fileIds`、`removedFileIds`、`operator` | 仅保存反馈；返回 `issue` 及反馈时间，不代表确认归因 |
| `issueConfirm` | `/boundary/confirm` | `issueIds`、`boundaryType`、`boundaryStatus`、`analysisNote`、附件参数、`operator` | 检查 `confirmed`、`failed`、`errors`，逐项核对 `boundaryId/created/reused` |
| `issueConfirmManagement` | `/boundary/confirmManagement` | `issueId`、`analysisNote`、附件参数、`operator` | 转管理节能并删除原问题记录；核对 `caseId/deletedIssueId`，目标处理对象需进一步验证 |
| `issueExclude` | `/boundary/exclude` | `issueIds`、`analysisNote`、附件参数、`operator` | 检查 `excluded/failed/errors`，不等于整改或收益实现 |
| `issueManualMetrics` | `/boundary/manualMetrics` | `issueId`、`growthStartTime` | 修正起点并重算，返回 `issue` 的起点、增长量、天数、等级及状态 |
| `issueSingleScan` | `/boundary/singleScan` | `issueId`、`windowStart`、`windowEnd` | 重新扫描并更新指标；判定稳定可能级联删除该问题及相关对象。返回稳定结果不单独证明删除已完成 |

当前 schema 中 `issueId/issueIds/fileIds/removedFileIds` 为数值或数值数组；业务样例可能使用字符串。遵循实际 schema，并验证转换无精度丢失；不能把 `caseId` 自动当成管理节能 `problemId`。

`boundaryType/boundaryStatus` 从本轮字典查询结果映射，确认边界前完成查询；反馈保存中需要填写这些字段时同样使用有效映射。`problemDestination` 不属于本次两组字典的覆盖范围，仍须依据明确契约或可靠上下文填写。可选且无关时按 schema 省略，不复制样例编码作为默认。

附件新增、保留和删除需区分；`removedFileIds` 仅包含用户明确移除的文件。未明确覆盖语义时不发送空数组去替代已有附件。文件上传、下载仅在相应工具已注册且项目归属明确时使用，缺上传能力不编造 ID。

## 状态能力边界

当前能力集合没有独立的增长问题详情、完整时间线、边界台账详情查询保证。问题卡的完整、当前且可信业务上下文可以用于动作校验；仅有过期记忆、查询成功或空结果不能证明当前状态。实际环境补充相应只读能力后可使用，不需要坚持旧的缺口判断。

日能耗查询不保证读回确认状态，不能将其当作通用写后状态检查。动作回执能确认的结果直接报告；回执之外的对象存在性、关联与副作用，需使用对应只读能力核实。无核实能力则明确待核实，不自动重复执行。

## 图片上传接口

业务证据文件统一调用 `upload`（`/files/upload`）。支持图片、PDF、Word、Excel、TXT、ZIP，单个文件不超过 20 MB。调用使用 `uploadDTO`，而非业务接口的 `dto`：

| 字段 | 取值 |
|---|---|
| `tenantCode`、`projectCode` | 当前绑定租户和项目 |
| `fileName` | 真实文件名，包含扩展名 |
| `base64` | 真实文件内容的 Base64 编码，不含 `data:...;base64,` 前缀 |

上传前核对文件可读性、类型和大小；不把本地路径或 URL 当作文件内容，不在回复或日志中输出 Base64。上传成功后读取 `data.id`，保留 `name/url` 供识别。只有真实返回的文件 ID 才能传给业务接口的 `fileIds`；文件名、URL、聊天附件标识均不能代替。

已确认属于当前项目的文件 ID 直接复用；跨项目 ID 不直接关联，有原文件且授权当前项目保存时重新上传。ID 按目标工具 schema 转换并保留精度，不向不支持附件的接口追加 `fileIds`。实际工具不可用、文件不可读或上传失败时明确受阻，不虚构上传结果。
