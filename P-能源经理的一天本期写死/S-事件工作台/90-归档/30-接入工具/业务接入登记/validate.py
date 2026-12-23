#!/usr/bin/env python3
"""接入登记校验器：确定性判定业务填的登记 JSON 能不能用。

用法：
    python3 validate.py 示例/用能增长.json
    python3 validate.py 我的登记.json --schema schema.json

退出码：0 = 全部通过（可能带提醒）；1 = 有错误，不能生成配置。
"""

import argparse
import json
import re
import sys

ERRORS = []
WARNINGS = []


def err(code, where, msg, fix):
    ERRORS.append((code, where, msg, fix))


def warn(code, where, msg, fix):
    WARNINGS.append((code, where, msg, fix))


def load(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def check_scope(d, sch):
    sc = d.get("scope") or {}
    if sc.get("manual_only") is not True:
        err("E022", "scope.manual_only",
            "没有确认只推送需要人工介入的事件",
            "只推必须由人查看、判断或提交才能结束的事件；在登记里写 scope.manual_only = true")
    if not str(sc.get("criteria") or "").strip():
        err("E022", "scope.criteria", "没写什么算需要人工介入",
            "用业务自己的判断条件写清判定口径，如：偏差超阈值且系统无法自动归因或关闭")
    ex = sc.get("not_pushed")
    if not isinstance(ex, list) or len([x for x in ex if str(x).strip()]) < 2:
        warn("W009", "scope.not_pushed", "不推的事件例子少于 2 类",
             "至少举 2 类不应推送的事件，帮来源系统对齐筛选口径")


def check_header(d, sch):
    biz = (d.get("business") or {}).get("name")
    if not biz:
        err("E000", "business.name", "没有业务名称", "填这个业务叫什么，如 用能增长 / 巡检异常")

    h = d.get("header", {})
    for key, label in [("title", "事件标题"), ("subtitle", "副标题"), ("description", "事件描述")]:
        item = h.get(key) or {}
        if not item.get("field"):
            err("E001", f"header.{key}", f"{label}没填取来源的哪个字段",
                "填来源字段名；这个业务确实没有，就写 none，并在表里说明")
        elif item.get("field") != "none" and not item.get("example"):
            warn("W007", f"header.{key}", f"{label}没有示例", "给一个真实样例，预览时对照用")

    pri = h.get("priority") or {}

    # 业务没有优先级时：固定一档
    if pri.get("fixed"):
        if pri["fixed"] not in sch["priority_levels"]:
            err("E002", "header.priority.fixed", f"固定值 {pri['fixed']} 不是高/中/低",
                "只能填 高 / 中 / 低")
        return

    mapping = pri.get("mapping") or {}
    values = pri.get("source_values") or []
    if not values:
        err("E002", "header.priority.source_values", "优先级没列来源取值",
            "把这套系统里优先级的全部取值列出来，如 P1/P2/P3；确实没有优先级就写 \"fixed\": \"中\"")
    for v in values:
        if v not in mapping:
            err("E002", f"header.priority.mapping.{v}", f"来源取值 {v} 没有对应到高/中/低",
                "每个来源取值都必须映射")
    for v, level in mapping.items():
        if level not in sch["priority_levels"]:
            err("E002", f"header.priority.mapping.{v}", f"映射值 {level} 不是高/中/低",
                "只能映射为 高 / 中 / 低")


def check_detail(d, sch):
    items = d.get("detail") or []
    allowed = {c["key"]: c for c in sch["detail_components"]}
    limits = sch["limits"]

    if not items:
        err("E003", "detail", "详情区没有任何展示项", "至少声明一项业务详情")
    if len(items) > limits["max_detail_items"]:
        warn("W005", "detail", f"展示项 {len(items)} 个，超过建议上限 {limits['max_detail_items']}",
             "详情区越长越没人看，考虑合并")
    if len(items) < 3:
        warn("W005", "detail", "展示项少于 3 项", "确认不需要给现场人员更多上下文")

    primary = 0
    for i, item in enumerate(items):
        where = f"detail[{i}]({item.get('name', '未命名')})"
        if not item.get("source_field"):
            err("E003", where, "没填绑定哪个来源字段", "填来源字段名；没有就不该展示")
        comp = allowed.get(item.get("component"))
        if not comp:
            err("E004", where, f"组件 {item.get('component')!r} 不在展示组件白名单",
                "从附录 C 里选：" + "、".join(f"{c['key']}={c['label']}" for c in allowed.values()))
            continue
        for req in comp["requires"]:
            if not item.get(req) and not (req == "options" and comp["key"] == "tag"):
                err("E005", where, f"组件「{comp['label']}」缺 {req}",
                    "数字/指标块必须给单位；标签必须给可选的枚举值")
        if item.get("is_primary"):
            primary += 1
            if comp["key"] != "metric":
                err("E006", where, "主指标的组件必须是「指标块」", "把组件改成 metric，或取消主指标标记")
    if primary > 1:
        err("E006", "detail", f"有 {primary} 个主指标", "主指标只能有一个，它决定列表卡显示哪个数")
    if primary == 0:
        warn("W001", "detail", "没有指定主指标", "列表卡将没有关键数字，建议选一项")


def check_aggregation(d, sch):
    agg = d.get("aggregation") or {}
    keys = agg.get("keys") or []
    if not keys:
        err("E018", "aggregation.keys", "聚合键为空", "填按什么合成一条待办，如 楼栋 + 楼层")
    if agg.get("time_window") not in sch["time_windows"]:
        err("E019", "aggregation.time_window", f"时间窗 {agg.get('time_window')!r} 不合法",
            "只能填 until_closed 或 fixed_hours")

    verb = agg.get("task_verb")
    if verb not in sch["task_verbs"]:
        err("E020", "aggregation.task_verb", f"动作词 {verb!r} 不在固定表里",
            "只能从这几个里选：" + "、".join(sch["task_verbs"]))


def check_form(d, sch):
    fields = d.get("form") or []
    allowed = {c["key"]: c for c in sch["form_components"]}
    limits = sch["limits"]
    code_re = re.compile(sch["code_rule"])

    if not fields:
        err("E008", "form", "没有任何反馈字段", "至少声明一个字段，或明确宣布不需要填任何内容")
    if len(fields) > limits["max_form_fields"]:
        err("E008", "form", f"字段 {len(fields)} 个，超过上限 {limits['max_form_fields']}",
            "表单越长填得越糊，考虑合并或删减")

    seen = {}
    codes_in_order = []
    for i, f_ in enumerate(fields):
        code = f_.get("code") or ""
        where = f"form[{i}]({code or '无编码'})"
        if not code_re.match(code):
            err("E008", where, f"字段编码 {code!r} 不合规", "小写字母开头，只含小写字母、数字、下划线，2–40 位")
        if code in seen:
            err("E009", where, f"字段编码 {code} 重复", "编码是唯一标识，不能重复")
        seen[code] = f_
        codes_in_order.append(code)

        if not f_.get("label"):
            err("E008", where, "字段没有名称", "填给人看的中文名")

        comp = allowed.get(f_.get("component"))
        if not comp:
            err("E010", where, f"组件 {f_.get('component')!r} 不在表单组件白名单",
                "从附录 D 里选：" + "、".join(f"{c['key']}={c['label']}" for c in allowed.values()))
            continue
        opts = f_.get("options") or []
        if comp["requires"] and "options" in comp["requires"] and not opts:
            err("E011", where, f"组件「{comp['label']}」必须给选项", "列出可选项")
        if opts:
            if len(opts) > limits["max_options"]:
                err("E011", where, f"选项 {len(opts)} 个，超过上限 {limits['max_options']}", "拆成两级或合并")
            if len(opts) > limits["max_select_options_recommended"] and comp["key"] == "radio_card":
                err("E011", where, f"单选卡片 {len(opts)} 个选项，超过 5 个",
                    "改用下拉 select")
            longest = max(len(str(o)) for o in opts)
            if (len(opts) <= limits["max_select_options_recommended"]
                    and comp["key"] == "select" and longest <= 6):
                warn("W002", where, f"下拉只有 {len(opts)} 个短选项", "选项少且短时单选卡片更好点")

    # 条件：只能引用前面已声明的字段，且只能一层
    def why_bad_ref(code, target, i):
        """把「引用不成立」拆成三种人话，避免一律说成‘不是前面的字段’"""
        if target == code:
            return "引用了字段自己"
        if target in codes_in_order[i + 1:]:
            return "引用的是排在后面的字段"
        return "引用的字段不存在"

    for i, f_ in enumerate(fields):
        code = f_.get("code") or f"form[{i}]"
        cond = f_.get("show_if")
        if cond:
            target = cond.get("field")
            if target not in codes_in_order[:i]:
                err("E012", f"form[{i}]({code})", f"显示条件{why_bad_ref(code, target, i)}：{target!r}",
                    "只能引用排在前面的其他字段")
            elif (seen.get(target) or {}).get("show_if"):
                err("E013", f"form[{i}]({code})", f"显示条件依赖的 {target!r} 自己就是条件显示的，形成两层",
                    "平台只支持一层依赖，把条件拍平")
        req = f_.get("required_when")
        if isinstance(req, dict) and req.get("type") != "always":
            target = req.get("field")
            if target not in codes_in_order[:i]:
                err("E014", f"form[{i}]({code})", f"必填条件{why_bad_ref(code, target, i)}：{target!r}",
                    "必填条件同样只能引用排在前面的字段")

    if not any(f_.get("component") == "attachment" for f_ in fields):
        warn("W004", "form", "没有附件字段", "确认现场取证不需要传照片")


def check_ai(d):
    fields = {f_.get("code"): f_ for f_ in (d.get("form") or [])}
    for i, a in enumerate(d.get("ai") or []):
        code = a.get("code")
        where = f"ai[{i}]({code})"
        if code not in fields:
            err("E016", where, f"AI 规则引用了不存在的字段 {code!r}", "删掉或补上字段")
            continue
        mode = a.get("fill")
        if mode not in ("auto", "manual_only"):
            err("E016", where, f"填充方式 {mode!r} 不合法", "auto 或 manual_only")
        if mode == "auto":
            if not a.get("evidence"):
                err("E017", where, "声明 AI 能自动填，但没说从哪里判断",
                    "至少给一个证据来源：conversation / photo / tool / event_field")
            if not a.get("positive_example"):
                warn("W003", where, "缺正例", "给一句\"什么说法应该归到哪个选项\"")
            if not a.get("negative_example"):
                warn("W003", where, "缺反例", "给一句\"什么情况下不许填\"，这是防 AI 乱猜的关键")

    declared = {a.get("code") for a in (d.get("ai") or [])}
    for code in fields:
        if code not in declared:
            warn("W006", f"form.{code}", "这个字段没有 AI 声明", "补一条（哪怕写 manual_only），否则 AI 行为未定义")


def check_writeback(d):
    wb = d.get("writeback") or {}
    smap = wb.get("status_map") or {}
    outcomes = []
    for f_ in d.get("form") or []:
        if f_.get("is_outcome"):
            outcomes = f_.get("options") or []
    if not outcomes:
        warn("W006", "form", "没有声明哪个字段是结论", "没有结论的业务可以不填，但回写映射会退化为只写状态")
    for v in outcomes:
        if not smap.get(v):
            err("E015", f"writeback.status_map.{v}", f"结论「{v}」没有对应的来源状态值",
                "每个结论都必须映射到一个来源状态")
    for v in smap:
        if outcomes and v not in outcomes:
            err("E015", f"writeback.status_map.{v}", f"映射里的 {v!r} 不是任何一个结论值", "删掉或改正")
    if not (wb.get("payload") or []):
        warn("W006", "writeback.payload", "回写没勾任何内容", "默认至少回传状态；确认是否只要状态")


def check_analysis(d, sch):
    items = d.get("analysis")
    if items is None:
        warn("W008", "analysis", "没有声明分析数据",
             "如果 AI 分析还需要看事件头和详情字段以外的数据（序列或表格），在这里声明；确实不需要就写 []")
        return
    if not isinstance(items, list):
        err("E021", "analysis", "分析数据必须是数组", "每个数据集一项，没有就写 []")
        return
    if not items:
        warn("W008", "analysis", "分析数据为空", "确认 AI 只需事件头和详情字段就能分析")
    code_re = re.compile(sch["code_rule"])
    seen = set()
    for i, a in enumerate(items):
        code = a.get("code") or ""
        where = f"analysis[{i}]({code or '无编码'})"
        if not code_re.match(code):
            err("E021", where, f"数据集编码 {code!r} 不合规",
                "小写字母开头，只含小写字母、数字、下划线，2–40 位")
        if code in seen:
            err("E021", where, f"数据集编码 {code} 重复", "编码不能重复")
        seen.add(code)
        if not a.get("label"):
            err("E021", where, "数据集没有名称", "填给业务看的名字，如 日能耗曲线")
        kind = a.get("kind")
        if kind not in sch["analysis_kinds"]:
            err("E021", where, f"形态 {kind!r} 不合法", "只能填 series（时间序列）或 table（表格）")
        if not a.get("description"):
            err("E021", where, "没写说明", "写清楚覆盖什么范围、什么粒度、每个数怎么读")
        if not a.get("source_field"):
            err("E021", where, "没填绑定哪个来源字段", "填来源字段名")
        if kind == "series":
            x = a.get("x") or {}
            if not x.get("name") or not x.get("label"):
                err("E021", where, "序列没声明 x 列", "写 x 的列名（如 date）和含义（如 日期）")
        cols = a.get("columns")
        if kind in ("series", "table"):
            if not isinstance(cols, list) or not cols:
                err("E021", where, "没声明列", "列出每一列的列名、含义和单位")
            else:
                col_names = set()
                for j, c in enumerate(cols):
                    cn = c.get("name") or ""
                    if not cn or not c.get("label"):
                        err("E021", f"{where}.columns[{j}]", "列缺列名或含义", "每列至少写 name 和 label")
                    if cn in col_names:
                        err("E021", f"{where}.columns[{j}]", f"列名 {cn!r} 重复", "列名不能重复")
                    col_names.add(cn)
                if kind == "series" and (a.get("x") or {}).get("name") in col_names:
                    err("E021", where, "x 列和数值列重名", "x 列只在 x 里声明，columns 只放数值列")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("registration")
    ap.add_argument("--schema", default="schema.json")
    args = ap.parse_args()

    data = load(args.registration)
    sch = load(args.schema)

    check_scope(data, sch)
    check_header(data, sch)
    check_detail(data, sch)
    check_aggregation(data, sch)
    check_form(data, sch)
    check_ai(data)
    check_writeback(data)
    check_analysis(data, sch)

    def dump(title, rows):
        if not rows:
            return
        print(f"\n{title}（{len(rows)}）")
        for code, where, msg, fix in rows:
            print(f"  [{code}] {where}")
            print(f"        问题：{msg}")
            print(f"        怎么改：{fix}")

    dump("错误 —— 必须改完才能生成配置", ERRORS)
    dump("提醒 —— 不改也能上线，但建议看一眼", WARNINGS)

    print()
    if ERRORS:
        print(f"结果：不通过。{len(ERRORS)} 个错误，{len(WARNINGS)} 个提醒。")
        return 1
    print(f"结果：通过。{len(WARNINGS)} 个提醒。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
