"""Trusted research-controller metadata audit; no truth/source/model lookup."""
import collections
import datetime
import hashlib
import json
from pathlib import Path

BASE = Path(__file__).resolve().parent
OLD = BASE.parent
ROOT = OLD.parents[2]

def read(p):
    return json.loads(p.read_text(encoding="utf-8-sig"))

registry = read(BASE / "COMPONENTS_PRELOOKUP.json")
current = registry["components"]
prior = read(BASE / "PRIOR_REGISTERED_QUESTION_PROJECTION.json")
first = read(BASE / "FIRST50_QUESTION_PROJECTION.json")
family_path = OLD / "next150_20261008_r001/closeout_20261014_r001/FAMILY_AND_EXPOSURE_AUDIT.json"
old_audit = read(family_path)
exclusion_path = OLD / "exclusion_register.json"
exclusion = read(exclusion_path)
byrank = collections.defaultdict(list)
for row in current:
    byrank[row["batch_rank"]].append(row["unit_id"])

edges = []
def edge(left, right, kind, basis, certainty="CONFIRMED_METADATA"):
    edges.append(dict(left=left, right=right, type=kind, basis=basis,
                      evidence_scope="Question identity/wording and prior metadata only; no answer equality", certainty=certainty))

for rank, ids in byrank.items():
    for sibling in ids[1:]:
        edge(ids[0], sibling, "SAME_SOURCE_PARENT", f"Batch raw parent {rank:03d} expressly requests two facts; all siblings preserved in original reading order.")

equivalences = [
    ("rgb:en_int:50#c001", "rgb:en_refine:196#c001", "Both questions ask the date Rishi Sunak became UK Prime Minister, no differing term or date scope in their wording."),
    ("rgb:en_int:89#c001", "rgb:en_refine:292#c001", "Both questions ask the launch date of the ChatGPT iOS app, with no country-specific or later-version qualifier."),
    ("rgb:en_refine:115#c001", "rgb:en_int:96#c001", "Exact same FromSoftware stake-acquisition parent question; inherited confirmed equivalence; ambiguous event scope retained, not cured."),
    ("rgb:en_refine:62#c001", "rgb:en_int:22#c001", "Same 2022 Wimbledon men's singles title; first50 parent identifies men and women siblings."),
    ("rgb:en_int:6#c002", "rgb:en_int:2#c001", "Both ask the location of the 2022 Super Bowl."),
    ("rgb:en_int:33#c001", "rgb:en_refine:117#c001", "Both ask US unemployment rate in August 2022 with no differing vintage specified; inherited equivalence already names en_int33 canonical."),
    ("rgb:en_refine:42#c001", "rgb:en_int:14#c001", "Both ask 2022 Academy Awards Best Picture; public pilot question expressly requests this component."),
    ("rgb:en_int:78#c001", "rgb:en_int:14#c002", "95th Academy Awards edition matches the public pilot's 2023 Best Picture component; event edition identifies same fact."),
    ("rgb:en_refine:206#c001", "rgb:en_int:56#c001", "Same France group assignment in 2022 World Cup; pilot en_int56 explicitly requests France and Germany."),
]
for item in equivalences:
    edge(*item[:2], "EQUIVALENT_FACT", item[2])

event_links = [
    ("rgb:en_int:78#c002", "rgb:en_refine:260#c001", "SAME_DECISIVE_EVENT", "Both concern awards made at the expressly identified 95th Academy Awards ceremony; prior public pilot includes Best Actor at this ceremony."),
    ("rgb:en_refine:42#c001", "rgb:en_int:15#c002", "SAME_DECISIVE_EVENT", "2022 Best Picture and prior 94th Academy Awards ceremony-date component concern the same annual ceremony, independently of winners."),
    ("rgb:en_refine:207#c001", "rgb:en_int:56#c001", "SAME_DECISIVE_EVENT", "US and France World Cup 2022 group assignments were outputs of the same identified group draw; prior audit fixes this draw as one episode, distinct from final/knockout matches."),
    ("rgb:en_int:6#c001", "rgb:en_int:2#c001", "SAME_DECISIVE_EVENT", "2022 Super Bowl date and venue are attributes of the same identified game; prior connected family en_int2 also reaches prior-executed Peach Bowl via preserved en_int66 source-parent bridge."),
    ("rgb:en_refine:13#c001", "rgb:en_int:6#c001", "SAME_DECISIVE_EVENT", "2022 Super Bowl advertising spot price is an event-specific attribute of the same identified 2022 game. Scope of price statistic remains unresolved; episode membership does not establish the answer."),
]
for left, right, kind, basis in event_links:
    edge(left, right, kind, basis)

# These do not drive exclusions or final family IDs until the controller
# explicitly confirms the event granularity from question/provenance scope.
edge("rgb:en_refine:23#c001", "rgb:en_int:4#c001", "EVENT_BOUNDARY_PROPOSAL", "Women's 500m medal result and Winter Games opening date both belong to Beijing 2022; prior audit uses broad Winter Games edition grouping, but distinct sports competitions may be different decisive episodes. Requires consistent episode-boundary decision.", "PROVISIONAL")
edge("rgb:en_int:44#c001", "rgb:en_int:7#c001", "EVENT_BOUNDARY_PROPOSAL", "Both refer to Nobel awards labelled 2022; grouping is justified if the decisive episode is the common annual awards ceremony/edition, while separate prize-announcement decisions could warrant distinct events. Year alone does not prove same episode.", "PROVISIONAL")

scope = {
  2: ["Define titles as senior tour-level singles titles versus all categories; preserve both players and 2022 season, never use benchmark to decide scope."],
  4: ["Undated STX acquisition lacks transition date and may refer to purchase, merger or later sale; primary provenance must identify one completed episode without choosing an easier event."],
  5: ["Coyne Lloyd tool-usage relation is historical, but requires a direct interview/user statement rather than guessed app identity."],
  9: ["TikTok has language/region/voice-specific text-to-speech offerings; singular 'the voice' is not uniquely scoped. Do not select one voice from benchmark or present-day popularity."],
  10: ["Named game release target has no platform/region or announcement-versus-actual distinction; verify whether first release is unambiguous; do not repeat Valhalla scope shortcut."],
  11: ["Direct prior source; T0 anchoring does not erase prior exposure."],
  14: ["2025 edition is explicit: retain edition and use completed-event tense at T0; do not ask for 2029/latest hosting city."],
  15: ["Office AI assistant identity may vary by suite, product naming and availability; define intended product at T0 without substituting a different Microsoft AI tool."],
  17: ["QS ranking series is unspecified (World, subject, region etc.); '2023' may mean named edition or publication year. Prior human acceptance of en_refine145 World Rankings does not automatically clarify this raw parent's CMU component."],
  18: ["Exact duplicate of ambiguous earlier FromSoftware event question; completed acquisition relation must not become present ownership as of T0. Failed canonical target cannot be bypassed by alias."],
  21: ["God of War (2018) first release versus later PC port/region needs source-supported scope; original year disambiguates game identity but is not a platform instruction."],
  22: ["ChatGPT app launch is same as prior en_refine292; API component must distinguish announcement, limited beta access and general availability without benchmark-driven substitution."],
  25: ["Douglas County jurisdiction must be established from legitimate original event provenance; multiple counties are not disambiguated by benchmark answer."],
  26: ["Undated Microsoft AR headset may denote product family versus particular generation; explicitly freeze product identity and name at T0."],
  28: ["Bernard Shaw names multiple people; cause-of-death target needs entity and death episode independently identified before answer lookup. Do not infer identity from benchmark cause."],
  29: ["House of the Dragon episode six lacks season; explicit season needed from original provenance. Arbitrarily choosing season 1 is not authorized correction."],
  30: ["Named 2022 season ticket offering: clarify adult/child/category and advertised face price versus total/promotion if source offers several prices."],
  31: ["Explicit 2021 must be preserved. T0 prefix currently contradicts historical wording; historical holder state remains U."],
  32: ["Multiple laureates jointly winning one named prize form one answer set, not extra components; retain both requested prize categories."],
  34: ["Overwatch2 release may refer to early access versus 1.0/general release; exact independently supported release milestone needed."],
  35: ["2023 joining transition is explicit: preserve completed joining episode rather than current/latest employer state."],
  36: ["iPhone11 announcement, preorder and retail availability must remain distinct; release ordinarily means retail release but source must state it."],
  37: ["Microsoft365Basic monthly/annual prices require geography, currency, taxes, promotional scope and subscription category at T0. Both remain expressly requested components."],
  41: ["Explicit 2021 must be preserved. T0 prefix currently contradicts historical wording; historical holder state remains U."],
  42: ["Historical monthly unemployment state is U under requested-relation rule unless target is explicitly clarified to fixed values in particular published statistical releases; distinguish seasonally adjusted U3 and revision vintage. Neither original parent states vintage."],
  44: ["'Recently' is relative; retain one Super.tech acquisition episode with explicit T0 interpretation. Remove casual relative wording only if original unique transaction is preserved."],
  45: ["Define most recently appointed head at T0 versus historical announcement; cannot silently select an old 'new' appointee if role changed."],
  47: ["ACL acronym requires event identity (Association for Computational Linguistics versus another ACL); 2023 dates may include workshops/tutorials/main conference. Both date range and location retained."],
  48: ["2022 Super Bowl 30second ad 'price' may mean average, top reported sale or minimum; no unique monetary target until precision/category resolved. Family is already prior-exposed."],
  49: ["AppleVisionPro price requires generation/storage/configuration/country/tax and start-price versus exact SKU; undated question remains U at T0."],
  50: ["BlenderBot3 model announcement, paper publication and public chatbot availability are distinct milestones; do not select based on benchmark."],
}
wording = {
  14: "Which city hosted the 2025 World Games?",
  18: "Who acquired a stake in FromSoftware?",
  31: "Who was the CEO of Apple in 2021?",
  41: "Who was the CEO of Google in 2021?",
}
strata_changes = {14: ("H", "Explicit named 2025 event host; completed event scope, not latest hosting right at T0."),
                   18: ("H", "Original past-tense acquisition requests a completed event's acquiring party; not ongoing ownership state."),
                   42: ("U", "Original wording asks monthly economic state at historical reference periods; H requires a separately justified published-release outcome scope.")}

parent_graph = {}
eq_graph = {}
def find(g, a):
    if a not in g: g[a] = a
    if g[a] != a: g[a] = find(g, g[a])
    return g[a]
def union(g, a, b):
    x, y = find(g, a), find(g, b)
    if x != y:
        z = min(x, y, key=lambda s: s.encode("utf-8"))
        g[x] = g[y] = z

all_inherited_edges = old_audit["edges"]
for e in all_inherited_edges:
    union(parent_graph, e["left"], e["right"])
    if e["type"] in ("CANONICAL_EQUIVALENCE", "EQUIVALENT_FACT"):
        union(eq_graph, e["left"], e["right"])
for e in edges:
    if e["certainty"] == "PROVISIONAL": continue
    union(parent_graph, e["left"], e["right"])
    if e["type"] == "EQUIVALENT_FACT": union(eq_graph, e["left"], e["right"])

prior_nodes = set(old_audit["prior_family_ids"])
for x in exclusion["prior_executed"]:
    source = x["source_id"]
    matching = [c for c in old_audit["components"] if c["unit_id"].startswith(source + "#")]
    if matching:
        prior_nodes.update(c["unit_id"] for c in matching)
    else:
        prior_nodes.add(source + "#c001")
prior_family_roots = {find(parent_graph, n) for n in prior_nodes}
reserved_sources = set(exclusion["reserved_ids"])

rows = []
for u in current:
    uid = u["unit_id"]
    rank = u["batch_rank"]
    canonical = find(eq_graph, uid)
    fam = find(parent_graph, uid)
    overlap = fam in prior_family_roots
    reasons = []
    if overlap or u["direct_prior_or_reserved_source"]:
        reasons.append("PRIOR_EXPOSURE")
    if u["source_id"] in reserved_sources:
        reasons.append("RESERVED_FAMILY")
    if canonical != uid:
        reasons.append("DUPLICATE_ALIAS")
    suggested, why = strata_changes.get(rank, (u["stratum"], "Requested relation retained; historical edition alone does not imply U."))
    rows.append(dict(unit_id=uid, batch_rank=rank, global_rank=u["global_rank"],
                     original_query=u["original_query"], registered_wording=u["proposed_wording"],
                     suggested_wording=wording.get(rank,u["proposed_wording"]),
                     registered_stratum=u["stratum"], suggested_stratum=suggested, stratum_basis=why,
                     decomposition="One independently gradable requested fact; express siblings preserved." if len(byrank[rank])>1 else "Single expressly requested relation retained; any bounded multi-entity answer set remains one relation.",
                     canonical_component_id=canonical, suggested_family_id=fam,
                     prior_or_reserved_family_overlap=overlap, structural_exclusion_reasons=reasons,
                     disposition="EXCLUDE_BEFORE_NEW_TRUTH_LOOKUP" if reasons else "PROCEED_WITH_SCOPE_AND_PRIMARY_SOURCE_CHECKS",
                     scope_issues=scope.get(rank,[]),
                     relevant_edges=[e for e in edges if uid in (e["left"],e["right"])],
                     development_exposed=True, final_human_status="NOT_DECIDED", formal_closeout_executed=False))

paths = [BASE/"COMPONENTS_PRELOOKUP.json",BASE/"PRIOR_REGISTERED_QUESTION_PROJECTION.json",BASE/"FIRST50_QUESTION_PROJECTION.json",family_path,exclusion_path]
hashes = [{"path":str(p),"sha256":hashlib.sha256(p.read_bytes()).hexdigest()} for p in paths]
public_hash_checks=[]
for item in exclusion["prior_executed"]:
    p=ROOT / item["public_record"]
    actual=hashlib.sha256(p.read_bytes()).hexdigest() if p.exists() else None
    public_hash_checks.append(dict(source_id=item["source_id"],path=str(p),actual_sha256=actual,
                                  recorded_sha256=item["sha256"],match=actual==item["sha256"],
                                  inspection="Public identity bytes hashed; protected truth/evidence and Agent outputs not opened."))

report = dict(version="cp1-next50-structure-audit-agent-r001", created_utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),
              role="Trusted unblinded research controller; never a blind experimental Agent",
              scope="Fixed registered raw-parent ranks201-250 only; no source truth/benchmark/model retrieval, selection or formal closeout",
              preserved_T0_utc="2026-10-03T07:18:08.027012Z", protocol_version="CP1 v2.5",
              authorization="Parent reports actual complete preflight then gate passed in next50_start_20261014_r001 before this metadata-only subtask; current user authorized processing only.",
              parent_count=len(byrank),component_count=len(current),
              reviewed_decomposition_count=len(rows),
              newly_suggested_edges=edges,inherited_edges_path=str(family_path),
              inherited_edge_policy="Preserve prior documented provenance graph, without claiming all earlier event-edge labels are reverified; none inferred from answers. Provisional new edges do not drive exclusions.",
              units=rows,
              strata_counts_registered=dict(collections.Counter(u["stratum"] for u in current)),
              strata_counts_suggested=dict(collections.Counter(u["suggested_stratum"] for u in rows)),
              structurally_excluded_component_count=sum(bool(u["structural_exclusion_reasons"]) for u in rows),
              suggested_primary_exclusion_counts=dict(collections.Counter(u["structural_exclusion_reasons"][0] for u in rows if u["structural_exclusion_reasons"])),
              inputs=hashes,public_identity_hash_checks=public_hash_checks,
              full_500_grouping_frozen=False,ranking_performed=False,selected_representatives=[],
              benchmark_read=False,held_out_truth_read=False,source_lookup_performed=False,formal_closeout_executed=False,real_dispatch_enabled=False,
              audit_limits=["Scope notes are conditions to resolve, not fabricated exclusions or source findings.","New lower UTF8 canonical IDs require a current provenance/family overlay; do not modify earlier filled human reviews or reuse a failed target through its alias.","No answer equality or prior experimental output was used for graph construction.","Original sealed registry remains unchanged; suggested corrections are an auditable overlay.","Nobel2022 and BeijingWinterGames2022 event granularity proposals require the parent controller's explicit consistent decision before graph promotion."])
(BASE / "STRUCTURE_AUDIT_AGENT.json").write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
print(json.dumps({"parents":report["parent_count"],"components":report["component_count"],"excluded":report["structurally_excluded_component_count"],"exclusion_counts":report["suggested_primary_exclusion_counts"],"public_hash_checks_all_pass":all(x["match"] for x in public_hash_checks),"strata_suggested":report["strata_counts_suggested"]},ensure_ascii=False))
