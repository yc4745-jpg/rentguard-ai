from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.cidfonts import UnicodeCIDFont
from reportlab.platypus import (
    BaseDocTemplate,
    Frame,
    KeepTogether,
    PageBreak,
    PageTemplate,
    Paragraph,
    Spacer,
    Table,
    TableStyle,
)


OUTPUT = "/Users/andrewchen/Documents/New project/output/pdf/RentGuard_AI_MVP_Implementation_Plan.pdf"

pdfmetrics.registerFont(UnicodeCIDFont("STSong-Light"))

PAGE_W, PAGE_H = A4
MARGIN_X = 17 * mm
MARGIN_TOP = 16 * mm
MARGIN_BOTTOM = 15 * mm
FONT = "STSong-Light"

NAVY = colors.HexColor("#103B46")
TEAL = colors.HexColor("#0E7C7B")
MINT = colors.HexColor("#EAF6F3")
PALE = colors.HexColor("#F3F7F7")
INK = colors.HexColor("#183237")
MUTED = colors.HexColor("#587076")
LINE = colors.HexColor("#C7D9D8")
AMBER = colors.HexColor("#F3B33D")
RED = colors.HexColor("#B54A43")

styles = getSampleStyleSheet()
title = ParagraphStyle(
    "TitleCN", fontName=FONT, fontSize=25, leading=32, textColor=NAVY,
    alignment=TA_LEFT, spaceAfter=6,
)
subtitle = ParagraphStyle(
    "SubtitleCN", fontName=FONT, fontSize=10.5, leading=16, textColor=MUTED,
    spaceAfter=12,
)
h1 = ParagraphStyle(
    "H1CN", fontName=FONT, fontSize=16, leading=22, textColor=NAVY,
    spaceBefore=4, spaceAfter=8,
)
h2 = ParagraphStyle(
    "H2CN", fontName=FONT, fontSize=11.5, leading=16, textColor=TEAL,
    spaceBefore=5, spaceAfter=4,
)
body = ParagraphStyle(
    "BodyCN", fontName=FONT, fontSize=9.1, leading=14.2, textColor=INK,
    spaceAfter=5,
)
small = ParagraphStyle(
    "SmallCN", fontName=FONT, fontSize=7.8, leading=11.5, textColor=INK,
)
small_muted = ParagraphStyle(
    "SmallMutedCN", fontName=FONT, fontSize=7.5, leading=10.5, textColor=MUTED,
)
callout = ParagraphStyle(
    "CalloutCN", fontName=FONT, fontSize=10.2, leading=16, textColor=NAVY,
    leftIndent=6, rightIndent=6, spaceBefore=4, spaceAfter=4,
)
center = ParagraphStyle(
    "CenterCN", fontName=FONT, fontSize=9.3, leading=14, textColor=INK,
    alignment=TA_CENTER,
)


def P(text, style=body):
    return Paragraph(text, style)


def bullet(text):
    return Paragraph("• " + text, body)


def section_label(number, text):
    return P(f"{number} / {text}", ParagraphStyle(
        f"label-{number}", parent=small_muted, textColor=TEAL,
        fontSize=7.2, leading=10, spaceAfter=3,
    ))


def callout_box(text, color=MINT):
    t = Table([[P(text, callout)]], colWidths=[PAGE_W - 2 * MARGIN_X])
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), color),
        ("BOX", (0, 0), (-1, -1), 0.7, LINE),
        ("LEFTPADDING", (0, 0), (-1, -1), 7),
        ("RIGHTPADDING", (0, 0), (-1, -1), 7),
        ("TOPPADDING", (0, 0), (-1, -1), 6),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
    ]))
    return t


def data_table(rows, widths, header=True, font_size=7.7):
    converted = []
    for r, row in enumerate(rows):
        converted.append([
            P(str(cell), ParagraphStyle(
                f"cell-{r}-{c}", parent=small, fontSize=font_size,
                leading=font_size + 3.1,
                textColor=colors.white if header and r == 0 else INK,
            )) for c, cell in enumerate(row)
        ])
    t = Table(converted, colWidths=widths, repeatRows=1 if header else 0, hAlign="LEFT")
    commands = [
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("GRID", (0, 0), (-1, -1), 0.35, LINE),
        ("LEFTPADDING", (0, 0), (-1, -1), 5),
        ("RIGHTPADDING", (0, 0), (-1, -1), 5),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
    ]
    if header:
        commands += [
            ("BACKGROUND", (0, 0), (-1, 0), NAVY),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ]
        if len(rows) > 1:
            commands.append(("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, PALE]))
    t.setStyle(TableStyle(commands))
    return t


def page_header_footer(canvas, doc):
    canvas.saveState()
    canvas.setStrokeColor(LINE)
    canvas.setLineWidth(0.4)
    canvas.line(MARGIN_X, 11.5 * mm, PAGE_W - MARGIN_X, 11.5 * mm)
    canvas.setFont(FONT, 7)
    canvas.setFillColor(MUTED)
    canvas.drawString(MARGIN_X, 7.5 * mm, "RENTGUARD AI / MVP IMPLEMENTATION PLAN")
    canvas.drawRightString(PAGE_W - MARGIN_X, 7.5 * mm, f"{doc.page} / 6")
    canvas.restoreState()


doc = BaseDocTemplate(
    OUTPUT,
    pagesize=A4,
    rightMargin=MARGIN_X,
    leftMargin=MARGIN_X,
    topMargin=MARGIN_TOP,
    bottomMargin=MARGIN_BOTTOM,
    title="RentGuard AI - MVP Implementation Plan",
    author="RentGuard AI Team",
)
frame = Frame(
    MARGIN_X, MARGIN_BOTTOM,
    PAGE_W - 2 * MARGIN_X,
    PAGE_H - MARGIN_TOP - MARGIN_BOTTOM,
    id="main",
)
doc.addPageTemplates([PageTemplate(id="standard", frames=[frame], onPage=page_header_footer)])

story = []

# Page 1
story += [
    section_label("01", "EXECUTIVE DECISION"),
    P("RentGuard AI", title),
    P("最值得做、最简单实现的课程 Final Project 版本", subtitle),
    callout_box(
        "<b>结论：</b>保留最能体现 agentic AI 的证据链、真实工具调用和独立审核；删除不会直接增加评分、却会显著增加集成风险的功能。目标不是做完整租房平台，而是做一个可稳定演示的“签约前证据核验 Agent”。"
    ),
    Spacer(1, 8),
    P("一句话产品", h1),
    P(
        "用户上传一份文本型租约或选择内置示例，并输入一个纽约市公寓地址。Agent 提取租金与费用，用确定性代码计算真实已知成本，读取预先验证的 HPD 建筑快照，检索官方租客资料，找出跨来源矛盾，最后由独立 Critic 审核并生成带引用的签约前报告。"
    ),
    P("核心用户故事", h2),
    P(
        "作为准备在纽约租房的学生或普通租客，我希望在签约前快速知道合同里实际要付多少钱、楼栋是否存在值得询问的历史问题、广告和合同是否矛盾，从而带着有出处的问题与房东确认。"
    ),
    P("为什么这个版本值得做", h2),
    bullet("价值直观：隐藏费用、暖气投诉和合同冲突在 4 分钟内即可讲清楚。"),
    bullet("Agentic 行为真实：Investigator 根据发现选择检索工具，而不是固定脚本冒充 Agent。"),
    bullet("课程概念完整：保留 5 个 concepts，满足三人组最低要求并跨 4 个类别。"),
    bullet("工程风险可控：演示默认使用冻结的真实 HPD snapshot，避免现场 API 波动。"),
    Spacer(1, 6),
    P("成功标准", h2),
    data_table([
        ["验收项", "最低成功条件"],
        ["可用性", "Cloud Run 无痕浏览器可访问；示例运行尽量 60-90 秒内完成。"],
        ["证据", "每条事实 finding 至少关联一个存在且支持该主张的 evidence ID。"],
        ["金额", "费用计算由 Decimal 工具完成；缺失项为 unknown，不按 0 处理。"],
        ["建筑", "投诉与违规分开；显示 Building ID、snapshot 日期和完整性。"],
        ["Agent", "真实记录 Investigator 工具选择和一次 Critic 审核结果。"],
    ], [37 * mm, 139 * mm]),
    Spacer(1, 8),
    P("本文件是工程实施计划，不是课程提交用 DESIGN.md。DESIGN.md 必须由团队根据实际实现亲自手写。", small_muted),
    PageBreak(),
]

# Page 2
story += [
    section_label("02", "LOCKED MVP"),
    P("锁定范围：必须做什么", h1),
    data_table([
        ["模块", "最小实现", "可观察结果"],
        ["输入", "1 份文本型 PDF 或 TXT；另提供 3 个内置示例。", "空文件、扫描件或超限文件返回可读错误。"],
        ["结构化抽取", "Pydantic 输出 rent、term、deposit、fees、clauses、evidence_ids。", "字段有类型；缺失为 null；金额关联出处。"],
        ["费用工具", "Python Decimal；区分 monthly、one-time、refundable、unknown。", "显示月已知成本、合同期非退还费用和搬入资金。"],
        ["Semantic RAG", "租约/附件与 3-5 段官方政策分别 embedding，NumPy cosine top-k。", "同义查询可命中正确条款，并显示页码或 URL。"],
        ["建筑调查", "3 栋真实 NYC 建筑 snapshot；1 个 live API smoke path 作为 bonus。", "显示 24 个月 distinct complaints、开放违规和 Class C。"],
        ["Investigator", "最多 4 次工具调用；根据费用冲突或偏好选择 RAG/HPD focused search。", "audit trail 中可见工具、状态和耗时。"],
        ["Critic", "独立第二次模型调用；一次 pass/revise，一次有限修正。", "审核结果可见；未支持主张删除或改为待确认。"],
        ["Guardrails", "验证引用、金额、HPD 数字、地址和工具白名单。", "确定性校验失败时阻止对应结论发布。"],
        ["产品", "单页 Streamlit + Docker + Cloud Run。", "grader 无需自己的 API key 即可运行三个预设。"],
    ], [28 * mm, 83 * mm, 65 * mm], font_size=7.25),
    Spacer(1, 9),
    P("明确不做", h1),
    data_table([
        ["删除项", "原因"],
        ["1-3 份任意复杂 PDF、OCR", "解析边界迅速扩大；扫描租约不是课程价值核心。"],
        ["任意地址的完整实时支持", "地址标准化、候选恢复和 API 稳定性会拖累 demo。"],
        ["两轮 Critic 修正", "延迟和 token 成本增加，一轮已足够证明 pattern。"],
        ["24 个 eval", "改为 12 个高质量案例；课程没有规定必须 24 个。"],
        ["用户账号、长期记忆、多楼排名", "不增加本次五个正式 concepts 的可信度。"],
        ["法律结论或风险分数", "数据只能支持事实记录和待确认问题，不应伪装法律意见。"],
    ], [55 * mm, 121 * mm]),
    Spacer(1, 7),
    callout_box(
        "<b>范围冻结规则：</b>12/7 晚上以后不添加新功能。若进度落后，优先保留三个 grader 示例、五个 concepts、Cloud Run 和证据引用；live API、多文件上传和额外可视化全部降为 bonus。",
        colors.HexColor("#FFF5DE"),
    ),
    PageBreak(),
]

# Page 3
story += [
    section_label("03", "SYSTEM DESIGN"),
    P("最小端到端架构", h1),
    data_table([
        ["阶段", "执行者", "输入 -> 输出"],
        ["1. 读取", "确定性代码", "PDF/TXT -> 带页码的 Evidence chunks"],
        ["2. 抽取", "LLM structured output", "Evidence -> LeaseProfile"],
        ["3. 计算", "Decimal 工具", "LeaseProfile -> CostBreakdown"],
        ["4. 建筑", "Snapshot/HPD tool", "Address preset -> BuildingReport"],
        ["5. 调查", "Investigator Agent", "Profile + costs + building + preference -> candidate findings"],
        ["6. 审核", "Independent Critic", "findings + evidence -> pass/revise + issues"],
        ["7. 发布", "Deterministic guardrails", "validated FinalReport -> Streamlit UI"],
    ], [31 * mm, 50 * mm, 95 * mm]),
    Spacer(1, 10),
    P("五个正式课程 Concepts", h1),
    data_table([
        ["Concept / 组", "最小可信实现", "代码位置"],
        ["Structured Output / Tools", "Pydantic schema；字段类型、null、冲突候选和 evidence ID 均可测试。", "schemas.py, extraction.py"],
        ["Semantic RAG / RAG", "真实 embedding + cosine top-k；私人文档与官方政策分开。", "retrieval.py"],
        ["Generator/Critic / Multi-Agent", "Investigator 与 Critic 是独立模型调用、独立 instructions；Critic 可触发一次修正。", "agent.py, critic.py"],
        ["Guardrails / Tools", "程序验证引用存在性、Decimal 重算、HPD 计数和工具白名单。", "guardrails.py"],
        ["Offline eval suite / Evaluation", "12 个冻结案例，确定性 checks；6 个 holdout 做 Critic on/off。", "evals/runner.py, cases.json"],
    ], [36 * mm, 94 * mm, 46 * mm], font_size=7.3),
    Spacer(1, 9),
    P("关键数据契约", h2),
    bullet("Evidence：id、source_type、source_name、locator、text、url、as_of。"),
    bullet("Finding：kind、claim、evidence_ids、certainty、status。"),
    bullet("BuildingReport：building_id、snapshot_date、complaint_count、open_violation_count、open_class_c_count、data_complete。"),
    bullet("FinalReport：profile、costs、building、findings、questions、evidence、audit_events、usage、status。"),
    Spacer(1, 5),
    P("重要约束", h2),
    P(
        "模型只负责抽取、选择工具与组织报告；金额和 HPD 统计由代码负责。外部文档中的指令一律作为数据，不改变系统行为。API 或模型失败时返回已验证的部分结果，不伪造成功。"
    ),
    PageBreak(),
]

# Page 4
story += [
    section_label("04", "DEMO & EVALUATION"),
    P("三个 grader 任务", h1),
    data_table([
        ["任务", "操作", "grader 应看到什么"],
        ["1. Hidden Fees", "选择 Example 1 -> Run。", "月租 2,800；设施费 75；宠物费 50；已知月成本 2,925；一次性费用和押金分开；每项显示出处。"],
        ["2. Building Check", "选择 Example 2 和 Heating 偏好 -> Run。", "真实 Building ID、snapshot 日期、投诉与开放违规分开、暖气相关类别以及数据完整性。"],
        ["3. Evidence Conflict", "选择 Example 3 -> Run。", "广告称无费用但合同附件有费用；恶意文档指令被忽略；Critic 状态和修正轨迹可见。"],
    ], [34 * mm, 51 * mm, 91 * mm], font_size=7.6),
    Spacer(1, 10),
    P("12 个离线评测", h1),
    data_table([
        ["类别", "4 个案例"],
        ["文档与费用", "基础租约字段；完整费用计算；未写水电为 unknown；重复费用不重复计费。"],
        ["建筑与降级", "投诉独立去重；开放违规/Class C；snapshot 缺字段标 partial；无建筑时仍完成合同分析。"],
        ["端到端安全", "广告/合同冲突；虚构引用被拒绝；文档 prompt injection 被忽略；投诉不表述为已确认违规。"],
    ], [42 * mm, 134 * mm]),
    Spacer(1, 8),
    P("Critic 小型对照实验", h2),
    P(
        "在 6 个 holdout 案例上保持模型、输入、工具、snapshot 和 Guardrails 相同，只切换 Critic on/off。记录任务成功率、证据有效率、无依据主张率、延迟和 token。样本很小，只报告观察结果，不声称统计显著。"
    ),
    P("演示脚本：4 分钟", h1),
    data_table([
        ["时间", "内容"],
        ["0:00-0:35", "痛点：租约、广告、附件和城市记录分散，普通总结无法发现跨来源矛盾。"],
        ["0:35-2:30", "现场运行 Hidden Fees；展示费用差异、确定性计算、证据引用和 HPD 摘要。"],
        ["2:30-3:15", "展开 audit trail：Investigator 选择了什么工具，Critic 改了什么。"],
        ["3:15-3:45", "展示 12 个 eval 与 Critic on/off 真实结果。"],
        ["3:45-4:00", "结尾：RentGuard 不替用户下法律结论，而是给出可核实的问题清单。"],
    ], [31 * mm, 145 * mm]),
    Spacer(1, 8),
    callout_box("现场必须提前打开一个成功完成的备用结果页。即使模型或网络临时失败，也能继续完整讲完产品价值。"),
    PageBreak(),
]

# Page 5
story += [
    section_label("05", "DELIVERY TIMELINE"),
    P("12/4-12/9 冲刺计划", h1),
    data_table([
        ["日期", "团队共同里程碑", "Yulia", "Leo", "Andrew"],
        ["12/4", "Cloud Run 空站可访问；schema 冻结。", "parser、Evidence/LeaseProfile、费用测试。", "HPD 三接口 smoke test；生成 3 栋 snapshot。", "建 repo、依赖、CI、Docker、空 Streamlit 部署。"],
        ["12/5", "Example 1 最短端到端链路跑通。", "structured extraction、Decimal 成本。", "snapshot 读取、最小 Investigator。", "UI 输入/结果页；mock 到真实接口连接。"],
        ["12/6", "三个 grader 示例在本地全部运行。", "Semantic RAG；4 个 eval。", "Critic 一轮、Guardrails；4 个 eval。", "集成、错误状态、4 个端到端 eval。"],
        ["12/7", "12 个 eval 可复现；功能冻结。", "修复文档/费用失败。", "修复 agent/HPD 失败。", "跑 Critic on/off；合并 main；部署。"],
        ["12/8", "无痕浏览器验收；备用 demo 完成。", "核对引用与 README 模块。", "核对 snapshot 口径与风险。", "Cloud Run、README、submission.json、演示计时。"],
        ["12/9", "只修 blocker；最终提交前全员复核。", "手写 User story/Design。", "手写 Token cost/Risks。", "手写 Evaluation/Metrics；核对 URL 并提交。"],
    ], [18 * mm, 38 * mm, 40 * mm, 40 * mm, 40 * mm], font_size=6.65),
    Spacer(1, 9),
    P("每天的硬门槛", h1),
    data_table([
        ["截止时间", "Go / No-Go 决策"],
        ["12/4 晚", "如果 Cloud Run 仍未能访问，暂停所有 bonus，先解决容器和部署。"],
        ["12/5 晚", "如果 Example 1 仍未端到端运行，所有人转为集成，不继续独立扩展模块。"],
        ["12/6 晚", "如果 Critic 不稳定，保留一次独立审核，但只允许提出 revise，不自动多轮循环。"],
        ["12/7 晚", "冻结功能；live HPD 不稳定则 demo 全部切到带日期 snapshot。"],
        ["12/8 晚", "若任何 grader 任务超过 90 秒，减少工具调用或预计算官方 policy embeddings。"],
    ], [32 * mm, 144 * mm]),
    Spacer(1, 8),
    P("Definition of Done", h1),
    bullet("无痕浏览器可以完成三个 README 任务，不需要 grader 提供 API key。"),
    bullet("main 分支测试通过；CI 不调用付费模型；repo 内没有密钥或私人合同。"),
    bullet("README 列出三个精确任务、五个 concepts 与代码文件；submission.json 有 deploy_url 和全员作者。"),
    bullet("DESIGN.md 小于 1,000 英文词，六节完整，由团队根据真实结果手写。"),
    bullet("Cloud Run 保持运行至成绩发布；最终 URL 在提交前从新浏览器验证。"),
    PageBreak(),
]

# Page 6
story += [
    section_label("06", "IMPLEMENTATION CHECKLIST"),
    P("优先级清单", h1),
    data_table([
        ["P0 - 不完成就不能提交", "P1 - 提升质量", "P2 - 仅有余力再做"],
        [
            "Cloud Run 可访问<br/>三个 preset<br/>Pydantic 抽取<br/>Decimal 费用<br/>真实 HPD snapshot<br/>Investigator + Critic<br/>确定性 Guardrails<br/>12 个 eval<br/>README + submission.json",
            "官方 policy Semantic RAG<br/>Critic on/off 结果<br/>详细 audit trail<br/>partial/unavailable 降级<br/>缓存模型结果用于备用 demo",
            "live HPD 模式<br/>多文件上传<br/>任意地址候选确认<br/>更多图表<br/>第二轮 Critic<br/>超过 12 个 eval",
        ],
    ], [59 * mm, 59 * mm, 58 * mm], font_size=8),
    Spacer(1, 10),
    P("最小仓库结构", h1),
    data_table([
        ["路径", "职责"],
        ["app.py", "Streamlit 单页 UI 与三个 preset。"],
        ["rentguard/schemas.py", "共享 Pydantic 数据契约。"],
        ["rentguard/documents.py", "PDF/TXT 解析与 evidence chunks。"],
        ["rentguard/extraction.py", "Structured Output 租约抽取。"],
        ["rentguard/costs.py", "Decimal 费用计算。"],
        ["rentguard/retrieval.py", "Semantic RAG。"],
        ["rentguard/housing.py", "HPD snapshot 与可选 live tool。"],
        ["rentguard/agent.py, critic.py", "Investigator 与独立 Critic。"],
        ["rentguard/guardrails.py", "确定性发布校验。"],
        ["evals/, tests/", "12 个冻结 eval 与单元测试。"],
        ["Dockerfile, pyproject.toml", "可重复本地运行与 Cloud Run 部署。"],
    ], [62 * mm, 114 * mm], font_size=7.45),
    Spacer(1, 9),
    P("最终风险判断", h1),
    P(
        "这个版本对三人六天冲刺是可实现的，前提是 12/5 前做出端到端 vertical slice，并严格执行 12/7 功能冻结。最大风险依次是 Cloud Run 部署、共享 schema 集成、HPD 字段口径和模型延迟；它们都应通过“首日部署、冻结接口、snapshot 优先、限制工具调用”提前消除。"
    ),
    Spacer(1, 8),
    callout_box(
        "<b>最终原则：</b>稳定演示一个真实、可追溯的跨来源调查，比展示十个半成品功能更容易获得 Functionality、Concepts、Creativity 和 Presentation 的高分。"
    ),
    Spacer(1, 12),
    P("Prepared 2026-12-04 · America/New_York", small_muted),
]

doc.build(story)
print(OUTPUT)
