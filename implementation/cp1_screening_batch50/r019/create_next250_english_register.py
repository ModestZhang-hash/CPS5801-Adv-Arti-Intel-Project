"""Render an English review copy from the accepted ranks 251–500 closeout.

This is a reporting transform only. It does not alter source reviews, run new
screening, infer missing answers, or select experimental questions.
"""

from collections import Counter, defaultdict
from hashlib import sha256
import json
from pathlib import Path
import re


ROOT = Path(__file__).resolve().parents[3]
BATCH = ROOT / "outputs/01a1009e-37b2-77a0-ae7b-b06efb8e3eff/cp1_batch50/next250_20261018_r001"
CLOSEOUT = BATCH / "closeout_20261023_r005"
DEST = ROOT / "email/CP1_Next_250_Screening_Report_2026-10-23/CP1_Next_250_Raw_Record_Processing_Register_English.md"
HAN = re.compile(r"[\u3400-\u9fff]")

DECISIONS = {"可采纳": "Adopt", "不采纳": "Do not adopt", "待核实": "Requires verification"}
REASONS = {
    "PRIOR_EXPOSURE": "The connected question family overlaps prior executed or reserved work and is ineligible under the exposure rule.",
    "AMBIGUOUS_SCOPE": "The original question does not establish a single sufficiently defined factual or temporal target.",
    "DUPLICATE_ALIAS": "This is an equivalent representation of an existing component and does not create another sampling opportunity.",
    "INVALID_SOURCE_RECORD": "The required primary-source content, locator, or traceable source record was not complete at closeout.",
    "NO_AUTHORITATIVE_TRUTH": "An applicable authoritative reference for this exact question and time scope was not established at closeout.",
}
SPECIAL = {
    301: "Human acceptance was preserved, but the recorded Netflix material did not establish a locatable responsible-party source for the Season 3 date.",
    355: "The singular genre question still spans different label levels, including thriller and heist drama; its answer boundary was not frozen.",
    359: "The retained material was a launch announcement; a locatable primary report of actual sales on 13 October was missing.",
    383: "The human note itself identifies this item as a duplicate alias; it is not another independent candidate.",
    389: "The specific official Channel 4 programme page for the first-broadcast date was not entered in the traceable source record.",
    399: "The cited page of the 2023 annual report was not entered in the verifiable source record; an older directory pointed to a different report.",
    410: "The official NBC text supporting the Season 5 premiere was not entered in a verifiable source record.",
    414: "The cited cemetery register page was not entered with its link and snapshot hash.",
    431: "The original Sony announcement was not entered with a verifiable locator and snapshot.",
    448: "The programme's official winner interview was not entered with a verifiable locator and snapshot.",
    450: "The original question still needs a specified fiscal year and payment period before a unique amount can be determined.",
    463: "The DPC fine-status table applicable at T0 was not entered with a locator and snapshot.",
    479: "The retained post and July appointment material did not form a traceable tenure interval covering T0.",
}
AMBIGUITY_DETAIL = {
    (255, 1): "The all-around title lacks a specified gender and division.",
    (260, 1): "The price lacks a market, currency, exact GPU version, and price type.",
    (270, 1): "'Hosted' could refer to different WHCA roles, including the association president and featured entertainer.",
    (278, 1): "The recurring Meta Connect event lacks a year or edition.",
    (295, 1): "The Google AR-headset project lacks a period or project identifier.",
    (296, 1): "The Amazon product or version and the phrase 'in office' are not defined.",
    (297, 1): "The U.S. GDP rate lacks a real-versus-nominal definition and data vintage.",
    (297, 2): "The China GDP rate lacks a real-versus-nominal definition and data vintage.",
    (298, 1): "The question does not distinguish the AI-generated project or series from an individual episode title.",
    (300, 1): "The Meta computing system or announcement period is not identified; choosing RSC would add an unstated limit.",
    (303, 1): "The country, employment measure, and data version are unspecified.",
    (309, 1): "Multiple films are titled Lullaby; the year or other work identifier is missing.",
    (312, 1): "Susie Searches has a short and a feature version with different lead actors; the version is unspecified.",
    (312, 2): "Susie Searches has a short and a feature version; a shared director answer does not resolve the work identity.",
    (313, 1): "The awarding body and exact Lead Actor in a Drama Series category are unspecified.",
    (316, 1): "The year or other version identifier for the film Titanic is missing.",
    (317, 2): "'Candidates' could mean all first-round candidates or only the runoff candidates.",
    (319, 1): "The shuttle-van crash lacks a date or other unique incident identifier.",
    (325, 1): "The proposed headquarters plan or period is unclear; a historical site, regional office, and operating headquarters are different facts.",
    (350, 1): "The pension plan, funding event, and whether the amount is plan-specific or programme-wide are unspecified.",
    (353, 1): "The YouTube TV subscription tier and billing conditions for the 'new monthly price' are unspecified.",
    (355, 1): "The singular genre answer still crosses different label levels; the final closeout did not freeze one answer boundary.",
    (357, 1): "The applicable complete company set is unclear because the recorded MATANA lists differ on Microsoft and Meta.",
    (365, 1): "The question omits a verb, leaving announcement, product launch, and other Apple M2 events open.",
    (366, 1): "'President' is not a unique NFL office and cannot be silently changed to Commissioner.",
    (368, 1): "The FSD price lacks market, currency, and one-time-versus-subscription billing scope.",
    (384, 1): "The Wine OFF the Fox event lacks a year or particular occurrence.",
    (387, 1): "The Google foldable phone lacks a generation, year, or other product identifier.",
    (387, 2): "The release-date component inherits the unidentified Google foldable-phone target.",
    (400, 1): "The TGL season or first-season reference and planned-versus-actual start are not defined.",
    (401, 1): "The film version of Mulan is not identified; live action and animated voice roles cannot be conflated.",
    (408, 1): "The reviewer could not establish a sufficiently traceable incident and casualty reference within the available information window.",
    (412, 1): "The RTX 4080 launch price lacks market, currency, price type, and exact version.",
    (412, 2): "The RTX 4090 launch price lacks market and list-versus-transaction price scope.",
    (418, 1): "'New companion' does not identify a Doctor Who season or companion-change event.",
    (422, 1): "The Netflix Basic with Ads price lacks country or region and currency.",
    (422, 2): "The Netflix Basic without Ads price lacks country or region and currency.",
    (426, 1): "AMC+ early availability and the AMC channel premiere are different Season 11 release events.",
    (435, 1): "Nope includes multiple named horses, including Ghost and Lucky; the question identifies none of them.",
    (438, 1): "The adult and child portrayals of Lex Luthor in Titans are not distinguished.",
    (450, 1): "The applicable school year and annual-versus-half-year student funding period are unspecified.",
    (452, 1): "The August year, inflation metric, and year-over-year-versus-month-over-month rate are unspecified.",
    (452, 2): "The August year is missing and cannot be inferred from T0 or the benchmark.",
    (457, 1): "More than one Google product fits 'AI image editing tool'; the exact product or platform is missing.",
    (458, 1): "The TikTok CEO hearing lacks a year, committee, subject, or other unique event identifier.",
    (462, 1): "The reviewer could not verify a final U.S.-only debut-weekend gross on the required scope.",
    (470, 1): "The rental service, market, device toolkit, and rental period are unspecified.",
    (477, 1): "Several films are titled Sweetwater; the release-date component lacks a film identifier.",
    (477, 2): "Several films are titled Sweetwater; the director component lacks a film identifier.",
    (486, 1): "The Avengers could refer to the 1998 or 2012 film; the year or other identifier is absent.",
    (491, 1): "Avatar could refer to different films, including the 2004 and 2009 titles; the original question gives no year.",
    (495, 1): "'New AI company' lacks the formation or announcement event and relevant time scope.",
}
TRUTH_GAP_DETAIL = {
    (277, 2): "The Baidu product and time scope were unclear, and the listed official entry did not yield directly checkable content.",
    (284, 1): "The reviewer could not establish the reference answer within the available source and information window.",
    (347, 2): "The complete Stability AI founder set and corresponding company entity could not be verified; the Midjourney component is assessed separately.",
    (462, 2): "The recorded official worldwide gross was an estimate rather than a verified final result on the requested basis.",
}


def load(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def escape_cell(value):
    return str(value).replace("\\", "\\\\").replace("|", "\\|").replace("\r", "").replace("\n", " / ")


def clean(value):
    return " ".join(str(value).split())


def urls_for(unit):
    found = []
    seen = set()
    for source in (unit.get("assistant_source_records") or []) + (unit.get("supplemental_primary_source_records") or []):
        url = next((source.get(key) for key in ("url", "source_reference_url", "examined_url", "original_url")
                    if isinstance(source.get(key), str) and source[key].startswith(("https://", "http://"))), None)
        if not url or url in seen:
            continue
        seen.add(url)
        title = clean(source.get("title") or source.get("key") or source.get("publisher") or "Recorded source")
        if HAN.search(title):
            title = "Recorded source"
        found.append((title, url))
    return found


def history_for(unit):
    evidence = unit.get("human_review_evidence") or []
    labels = [DECISIONS.get(item.get("decision"), item.get("decision")) for item in evidence]
    if not labels:
        return DECISIONS[unit["human_decision"]]
    if len(labels) == 1 or labels[0] == labels[-1]:
        return labels[-1]
    return f"{labels[0]} -> {labels[-1]}"


def render():
    units_path = CLOSEOUT / "UNIT_LEDGER.json"
    parents_path = CLOSEOUT / "PARENT_LEDGER.json"
    state_path = CLOSEOUT / "RECONCILED_STATE.json"
    units = load(units_path)
    parents = load(parents_path)
    state = load(state_path)
    components = load(BATCH / "COMPONENT_LEDGER.json")["components"]
    proposed_wording = {item["unit_id"]: item["proposed_wording"] for item in components}
    assert len(units) == 300 and len(parents) == 250
    assert [p["processing_rank"] for p in parents] == list(range(251, 501))
    assert len({u["unit_id"] for u in units}) == 300
    assert len(proposed_wording) == 300
    assert Counter(u["formal_status"] for u in units) == {"PASS": 128, "EXCLUDED_PRE_RUN": 172}
    assert Counter(u["human_decision"] for u in units) == {"可采纳": 141, "不采纳": 159}
    assert Counter(u["stratum"] for u in units if u["formal_status"] == "PASS") == {"U": 13, "H": 115}
    assert Counter(u["primary_exclusion_reason"] for u in units if u["formal_status"] != "PASS") == state["counts"]["primary_exclusions"]
    assert sum(len(u.get("human_review_evidence") or []) > 1 for u in units) == 13
    by_rank = defaultdict(list)
    for unit in units:
        by_rank[unit["global_rank"]].append(unit)
    assert all(len(by_rank[p["processing_rank"]]) == len(p["component_ids"]) for p in parents)
    assert all(u.get("independent_answer") is not None for u in units if u["formal_status"] == "PASS")

    lines = [
        "# CP1 Processing Register for the Remaining 250 RGB Raw Records",
        "",
        "Prepared for instructor review | 23 October 2026",
        "",
        "This English register covers original processing ranks **251–500**. It is compiled from the completed human reviews and the final 23 October protocol closeout. It preserves each original English question, component identity, human decision history, final formal disposition, U/H stratum, registered family, and recorded source leads. The English screening-basis text is a concise rendering of the recorded status and primary reason; the original reviewer comments remain in the preserved audit records.",
        "",
        "## Scope and status conventions",
        "",
        "| Measure | Final count |",
        "| --- | ---: |",
        "| Raw parent records | 250 |",
        "| Effective question components | 300 |",
        "| Human decisions: Adopt / Do not adopt | 141 / 159 |",
        "| Formal dispositions: PASS / EXCLUDED_PRE_RUN | 128 / 172 |",
        "| Pending formal components | 0 |",
        "| PASS components: U / H | 13 / 115 |",
        "",
        "The original 22 October human review form was a historical snapshot with 134 adopted, 153 not adopted, and 13 requiring verification. Its 13 follow-up reviews are represented in the histories below. The final human and formal figures above come from the later closeout. **Adopt** is a human review decision; **PASS** is a distinct formal eligibility determination. Thirteen human-adopted components remain formally excluded because their admission requirements were not met. Exclusion does not establish that the underlying factual claim is false.",
        "",
        "CP1 protocol v2.5 and T0 `2026-10-03T07:18:08.027012Z` are unchanged. These are screening results, not a frozen selection frame or experimental outcomes. No representative ranking, question draw, model run, or real dispatch is represented here.",
        "",
        "## Index of the 250 raw records",
        "",
        "Each index row is one parent record; component decisions are shown separately. The detailed entries below give the final question wording, reference answer where formally admitted, exclusion basis where applicable, and recorded source links.",
        "",
        "| Global rank | Original record ID | Original question | Human review by component | Formal disposition by component | Detail |",
        "| ---: | --- | --- | --- | --- | --- |",
    ]
    for parent in parents:
        rank = parent["processing_rank"]
        group = sorted(by_rank[rank], key=lambda u: u["component_ordinal"])
        human = "; ".join(f"c{u['component_ordinal']:03d}: {history_for(u)}" for u in group)
        formal = "; ".join(f"c{u['component_ordinal']:03d}: {u['formal_status']}" for u in group)
        fields = [rank, f"`{parent['source_id']}`", parent["original_query"], human, formal,
                  f"[Record {rank}](#record-{rank})"]
        lines.append("| " + " | ".join(escape_cell(v) for v in fields) + " |")

    lines += ["", "## Individual processing records", ""]
    for parent in parents:
        rank = parent["processing_rank"]
        group = sorted(by_rank[rank], key=lambda u: u["component_ordinal"])
        lines += [f'<a id="record-{rank}"></a>', f"### Record {rank} — `{parent['source_id']}`", "",
                  f"Original source: `{parent['source_file']}`, position {parent['raw_position']}. "
                  f"This parent contains {len(group)} effective component{'s' if len(group) != 1 else ''}.", "",
                  "Original question:", "", f"> {parent['original_query']}", ""]
        for unit in group:
            ordinal = unit["component_ordinal"]
            formal = unit["formal_status"]
            label = DECISIONS[unit["human_decision"]]
            history = history_for(unit)
            reviewer = unit.get("human_screener") or "Not recorded"
            date = unit.get("human_review_date") or "Not recorded"
            wording = unit.get("frozen_wording_for_this_screened_component") or proposed_wording[unit["unit_id"]]
            wording_label = "Accepted component wording" if formal == "PASS" else "Proposed component wording at screening"
            lines += [f"#### Component {ordinal}: `{unit['unit_id']}`", "",
                      f"**{wording_label}:** {wording}", "",
                      f"**Human review:** {history} (final: {label}; reviewer: {reviewer}; recorded date: {date}).", "",
                      f"**Formal disposition:** `{formal}`. **Stratum:** `{unit['stratum']}`. "
                      f"**Registered family:** `{unit['family_id']}`.", ""]
            if unit.get("canonical_component_id") and unit["canonical_component_id"] != unit["unit_id"]:
                lines += [f"**Canonical component link:** `{unit['canonical_component_id']}`.", ""]
            if formal == "PASS":
                lines += [f"**Accepted reference answer:** {unit['independent_answer']}", ""]
                benchmark = (unit.get("benchmark_comparison") or {}).get("status")
                if benchmark:
                    lines += [f"**Original benchmark comparison:** `{benchmark}`. The benchmark is not treated as the authority for admission.", ""]
            else:
                reason = unit["primary_exclusion_reason"]
                lines += [f"**Primary exclusion reason:** `{reason}` — {REASONS[reason]}", ""]
                key = (rank, ordinal)
                if reason == "AMBIGUOUS_SCOPE" and key in AMBIGUITY_DETAIL:
                    lines += [f"**Specific scope issue:** {AMBIGUITY_DETAIL[key]}", ""]
                if reason == "NO_AUTHORITATIVE_TRUTH" and key in TRUTH_GAP_DETAIL:
                    lines += [f"**Specific evidence gap:** {TRUTH_GAP_DETAIL[key]}", ""]
            if rank in SPECIAL and (formal != "PASS" or rank in (345, 494)):
                lines += [f"**Case-specific closeout note:** {SPECIAL[rank]}", ""]
            if rank == 345 and formal == "PASS":
                lines += ["**Source-scope qualification:** The human-confirmed answer is retained. The source record does not claim a T0-day archive or a fully documented continuous tenure interval.", ""]
            if rank == 494 and formal == "PASS":
                lines += ["**Classification qualification:** The reviewer-confirmed stratum is U. The screening wording adds only the established T0; it does not add an unsupported 'first' qualifier.", ""]
            links = urls_for(unit)
            if links:
                lines.append("**Recorded source leads:**")
                lines.append("")
                for title, url in links:
                    lines.append(f"- [{title}](<{url}>)")
                lines.append("")
            elif formal == "PASS":
                lines += ["**Recorded source leads:** No URL is carried in this component's source-record list; consult the retained closeout and follow-up evidence for its admission basis.", ""]
        lines.append("---")
        lines.append("")

    lines += [
        "## Audit references and limits of this English rendering", "",
        "This register is an English review copy of the accepted screening state. It does not replace the original human review form or the final machine ledger. Reviewer comments are summarized through the final structured dispositions and case-specific closeout notes rather than reproduced word for word. Dates are recorded review dates; no unrecorded per-source reading times are inferred. Source links reproduce recorded leads and do not assert that this reporting transform performed a new source examination.", "",
        f"- Original human review form: `{(BATCH / 'CP1_batch250_screening.md').relative_to(ROOT).as_posix()}` (SHA-256 `{digest(BATCH / 'CP1_batch250_screening.md')}`).",
        f"- Final component ledger: `{units_path.relative_to(ROOT).as_posix()}` (SHA-256 `{digest(units_path)}`).",
        f"- Final parent ledger: `{parents_path.relative_to(ROOT).as_posix()}` (SHA-256 `{digest(parents_path)}`).",
        f"- Reconciled counts and final closeout: `{state_path.relative_to(ROOT).as_posix()}`; `{(CLOSEOUT / 'CLOSEOUT_REPORT.md').relative_to(ROOT).as_posix()}`.",
        "- Companion instructor report: `email/CP1_Next_250_Screening_Report_2026-10-23/report.md`.", "",
        "**Protocol SHA-256:** `1606d900490ae65785aff3307a90c52fd36820691e54eda2d16a1e099c10c9d1`.", "",
    ]
    result = "\n".join(lines)
    assert not HAN.search(result), "English register contains untranslated Chinese text"
    assert result.count("### Record ") == 250
    assert result.count("#### Component ") == 300
    assert result.count("**Accepted reference answer:**") == 128
    assert result.count("**Primary exclusion reason:**") == 172
    assert {(u["global_rank"], u["component_ordinal"]) for u in units if u["primary_exclusion_reason"] == "AMBIGUOUS_SCOPE"} == set(AMBIGUITY_DETAIL)
    if DEST.exists():
        previous = DEST.read_text(encoding="utf-8")
        assert previous.startswith("# CP1 Processing Register for the Remaining 250 RGB Raw Records\n"), \
            f"Refusing to overwrite a different file: {DEST}"
    DEST.parent.mkdir(parents=True, exist_ok=True)
    DEST.write_text(result, encoding="utf-8", newline="\n")
    print(json.dumps({"output": str(DEST), "bytes": DEST.stat().st_size,
                      "parents": 250, "components": 300, "pass": 128,
                      "excluded": 172, "human_adopt": 141, "human_reject": 159}, ensure_ascii=False))


if __name__ == "__main__":
    render()
