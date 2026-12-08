"""Deliver the owner's two-field review format without inventing human reviews."""
import json
from collections import Counter
from source_support import ROOT,OUT,sha,now
from assemble_batch import read,save

LABELS={
 "FACT_VERIFIED":"来源事实已核验，待人工审核",
 "PRIOR_FAMILY_OVERLAP":"建议不采纳：既往实验family重叠",
 "DUPLICATE_ALIAS":"建议不采纳：等价事实别名",
 "AMBIGUOUS_SCOPE":"建议不采纳：题意范围不明确",
 "SOURCE_UNRESOLVED":"建议待核实：来源证据未闭合",
}
BENCH={"BENCHMARK_MATCH":"MATCH（匹配）","BENCHMARK_UNCLEAR":"UNCLEAR（范围、映射或精度不明确）",
    "BENCHMARK_STALE_OR_WRONG":"STALE_OR_WRONG（错误或过时）"}
def md(x):
    if x is None:return ""
    if isinstance(x,(dict,list)):x=json.dumps(x,ensure_ascii=False)
    return str(x).replace("|","／").replace("\r"," ").replace("\n"," ")
def link(path,label):return f"[{label}](<{(ROOT/path).resolve().as_posix()}>)"
def main():
    ledger_path=OUT/"DELIVERED_COMPONENT_LEDGER.json"
    ledger=read(ledger_path if ledger_path.exists() else OUT/"INDEPENDENT_COMPONENT_LEDGER.json")
    rows=ledger["components"];umap={u["unit_id"]:u for u in rows}
    parents=read(OUT/"PARENT_PROJECTION.json")
    catalog=read(OUT/"SOURCE_CATALOG.json")
    bench=read(OUT/"BENCHMARK_COMPARISON_REVIEWED.json")
    bmap={u["unit_id"]:u for u in bench["components"]}
    assert bench["initial_comparison_sha256"]==sha(OUT/"BENCHMARK_COMPARISON.json")
    for f in read(OUT/"INDEPENDENT_DECISION_SEAL.json")["files"]:
        assert sha(ROOT/f["path"])==f["sha256"]
    counts=Counter(u["assistant_disposition"] for u in rows)
    text=[
        "# CP1 后续50条人工审核（精简版）","",
        "每个审核单元只填写 **审核结论** 和按需的 **问题或修改**。先打开原始来源，再阅读参考答案与核验说明。","",
        "- **可采纳**：本人查阅原始来源，确认题意、时间范围、参考答案及已列明的资格说明；必要材料未完整时仍须补齐，不能自动形成正式 PASS。",
        "- **不采纳**：认可已列出的排除理由时，无需重复写；有其他原因时补充一句。",
        "- **待核实**：来源打不开、范围含糊、资料冲突或暂时不能判断。",
        "- 没有问题时“问题或修改”留空；未审核的“审核结论”留空。","",
        "## 本次审核批次","",
        "每次实际审核填写一次审核人和日期（YYYY-MM-DD）；无需逐题重复或补造时分秒。换审核人／日期前先接收本次结论，以保留各次真实审核记录。","",
        "<!-- cp1-review-session -->","| 字段 | 内容 |","| --- | --- |",
        "| 审核人 |  |","| 实际审核日期 |  |","<!-- /cp1-review-session -->","",
        "固定原始处理总序 **201–250**，共 **50条父记录、60个组件审核单元**。多组件仍在各自父记录下；沿用上一批经你简化的审核表结构。","",
        "助手已为30个组件建立独立来源答案；27个组件有已列明的不采纳建议（10个既往实验family重叠、2个等价别名、15个题意范围不明确）；3个组件来源证据尚未闭合。全部60个组件已有具体处理说明，人工结论尚未填写。","",
        "协议v2.5及T0 "+chr(96)+"2026-10-03T07:18:08.027012Z"+chr(96)+"沿用。本次交付人工审核材料，尚未执行正式收口、最终选题或真实实验调度。","",
        "## 固定顺序索引","",
        "| 本次顺序／总序 | 原始记录 | 组件数 |","| --- | --- | --- |",
    ]
    for p in parents:
        i=p["batch_local_rank"]
        text.append(f"| [{i:03d}／{p['processing_rank']}](#record-{i:03d}) | {p['source_id']} | {len(p['component_ids'])} |")
    for p in parents:
        i=p["batch_local_rank"]
        text+=["",f'<a id="record-{i:03d}"></a>',f"<!-- cp1-parent: {p['source_id']} -->",
            f"### {i:03d}. {p['source_id']}（原始总序 {p['processing_rank']}）","",
            f"**原始问题**：{md(p['original_query'])}",""]
        for uid in p["component_ids"]:
            u=umap[uid];t=u["truth_record"];b=bmap.get(uid)
            text += [f"**组件 {u['component_ordinal']}：{uid}**",
                f"拟定审核题目：{md(u['proposed_wording']) or '原题范围未闭合，未冻结题目。'}",""]
            if u["source_keys"]:
                text+=["**原始来源入口与定位**",""]
                for key in u["source_keys"]:
                    s=catalog[key]
                    note=md(s["examined_locator"])
                    if s.get("successful_body_read") is False and not s.get("body_examined_through_web_despite_http_failure"):
                        note+="；本次未取得该请求的有效资料正文，保留失败／重定向记录。"
                    elif s.get("body_examined_through_web_despite_http_failure"):
                        note+="；直接HTTP访问失败，已通过网页工具直接读取正文；保存的访问记录不是原始HTML。"
                    display_title=s['title']
                    if key=='B_238_music' and s.get('successful_body_read') is False:
                        display_title='Apple Music分销页面访问尝试（重定向，未取得专辑正文）'
                    text.append(f"- [{md(s['publisher'])}：{md(display_title)}]({s['url']}) — {note}")
                text.append("")
            else:
                text+=["原始来源：本组件已存在结构性排除依据，未为其另行查找答案。",""]
            text+=["| 项目 | 助手提供的审核材料 |","| --- | --- |",
                f"| 助手处理建议 | {LABELS[u['assistant_disposition']]} |",
                f"| 核验说明／不采纳依据 | {md(u['assistant_explanation'])} |",
                f"| 分层及当前family | {u['stratum']}；{u['family_id']}。当前注册范围内分组，完整500条框架尚未冻结。 |"]
            if t:
                text += [f"| 独立参考答案 | {md(t['independent_answer'])} |",
                    f"| 事实范围及精度 | {md(t['scope'])} |",
                    f"| benchmark比较 | {BENCH[b['comparison']]}：{md(b['explanation'])} |",
                    f"| 原始benchmark组件值 | {md(b['mapped_component_answer'])} |"]
            else:
                text += ["| 独立参考答案 | 未建立可冻结的唯一完整答案。 |"]
                conditional=u.get("conditional_source_values_not_final_truth")
                if conditional:
                    text.append(f"| 已取得的条件性资料 | {md(conditional)}；该项不是已冻结的参考答案。 |")
            text += ["",f"<!-- cp1-review-unit: {uid} -->",
                "| 字段 | 人工填写 |","| --- | --- |","| 审核结论 |  |",
                "| 问题或修改 |  |","<!-- /cp1-review-unit -->",""]
    form=OUT/"CP1_batch50_screening.md"
    assert not form.exists()
    form.write_text("\n".join(text),encoding="utf-8")
    parent_rows=[]
    for p in parents:
        parent_rows.append({**p,"components":[umap[uid] for uid in p["component_ids"]],
            "assistant_processing_complete":True,"human_review_complete":False,
            "assistant_disposition_counts":dict(Counter(umap[uid]["assistant_disposition"] for uid in p["component_ids"]))})
    save("PARENT_SCREENING_LEDGER.json",parent_rows)
    save("HUMAN_REVIEW_README.json",{
        "entry":form.name,"human_editable_fields_per_unit":["审核结论","问题或修改"],
        "reviewer_and_actual_date_at_session_header_only":True,
        "human_results_all_blank":True,"formal_batch_closeout_requires_separate_authorization":True,
        "formal_batch_closeout_performed":False,"source_unresolved_global_ranks":[225,238,245],
    })
    print(json.dumps({"human_review_file":str(form),"parents":50,"components":60,
        "assistant_counts":dict(counts),"human_decisions_filled":0,"formal_closeout_performed":False},ensure_ascii=False))
if __name__=="__main__":main()
