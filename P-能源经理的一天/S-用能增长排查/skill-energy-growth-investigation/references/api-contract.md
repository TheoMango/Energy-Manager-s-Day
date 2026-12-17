# 接口映射（AI 只读）

AI 只能调用本文件的只读工具。写接口与附件上传见 [写契约](action-contract.md)，**后端专用，禁止暴露给 AI 工具列表**。完整能力对照（读 / 写 / 谁能调）见 [写契约 §0](action-contract.md#0-能力对照)。

## 只读查询

| MCP 名称 | 业务路径 | 参数要素 | 关键输出 |
| --- | --- | --- | --- |
| `issueDailyGrowth` | `/boundary/issues/dailyGrowth` | `issueId`、`startDate`、`endDate` | `windowStart/windowEnd`、`scanWindowStart/scanWindowEnd`、`growthStartTime`、顶层增长指标、`details`、`summary` |
| `issueBaselineDetail` | 基线详情，实际路由由 MCP 封装 | `issueId` | `baselineVersion`、回路、能源、`sampleCount`、`qualityFlag/qualityFlagLabel`、`yearlyCoverage`、`longestMissingDays` |

基线详情的路由描述存在双斜线差异，使用注册 MCP，不自行拼装或修正 HTTP 路径。仅取得基线质量不代表取得全部冻结日数据、起止日期或历史版本。

## 边界类型/状态枚举

本期不调用字典接口。使用工作台提供的约定枚举：

- 8 类边界类型（0–7）
- 4 类边界状态（0–3）

向用户展示 `name`；结构化建议可写 `name` 或 `code`，工作台校验并映射；写回传 `code`。枚举只定义可选值，不证明某个问题已满足合同或核定条件。

## 状态能力边界

当前只读能力没有独立的增长问题详情、完整时间线、边界台账详情查询保证。工作台提供的事件状态和上下文可用于分析；仅有过期记忆、查询成功或空结果不能证明当前状态。

日能耗查询不保证读回确认状态，不能当作写后状态检查。写入结果由工作台后端回执；AI 不调用写接口。

## 写接口

`issueFeedback`、`issueConfirm`、`issueConfirmManagement`、`issueExclude`、`issueManualMetrics`、`issueSingleScan`、`upload` 全部在 [写契约](action-contract.md) 中，属于工作台后端，不属于 AI。
