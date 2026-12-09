"""Create a narrow, reviewable second-cluster adaptation of the accepted runner."""
import difflib
from pathlib import Path
HERE=Path(__file__).resolve().parent
PROJECT=HERE.parents[2]
FIRST=PROJECT/'implementation/natural_rgb_first_formal_cluster'
source=(FIRST/'r003/resume.py').read_text(encoding='utf-8')
text=source
text=text.replace('"""One locked RGB cluster continuation; no selection or retrieval entry point."""','"""Execute only the independently locked second question; accepted r003 algorithms."""')
text=text.replace("EXEC = PROJECT / 'execution/natural_rgb_first_formal_cluster/r003'", "EXEC = PROJECT / 'execution/natural_rgb_second_formal_cluster/r001'")
text=text.replace("OUT = PROJECT / 'output/natural_rgb_first_formal_cluster/r003'", "OUT = PROJECT / 'output/natural_rgb_second_formal_cluster/r001'")
text=text.replace("str(HERE.parent/'r001')", "str(PROJECT/'implementation/natural_rgb_first_formal_cluster/r001')")
text=text.replace("str(HERE.parent/'r002')", "str(PROJECT/'implementation/natural_rgb_first_formal_cluster/r002')")
text=text.replace("CLUSTER = 'nrgc-efbd68cc56b9c9698d0cb30a'\nQUESTION = 'rgb:en_refine:160'", "_qpath = EXEC/'QUESTION_RECORD_PUBLIC.json'\n_locked = json.loads(_qpath.read_text(encoding='utf-8')) if _qpath.exists() else {}\nCLUSTER = _locked.get('question_cluster_id', 'UNPREPARED')\nQUESTION = _locked.get('question_id', 'UNPREPARED')")
start=text.index('def bind_sources():')
end=text.index('def evaluator_wire(',start)
text=text[:start]+text[end:]
start=text.index('def prepare():')
end=text.index('def catalog_check(',start)
text=text[:start]+text[end:]
text=text.replace("'natural_rgb_resume_r003'", "'natural_rgb_second_formal_r001'")
text=text.replace('FIRST_CLUSTER_SUMMARY.json','SECOND_CLUSTER_SUMMARY.json')
text=text.replace("'formal_r003'", "'second_formal_r001'")
text=text.replace("'formal_r003_terminal'", "'second_formal_r001_terminal'")
text=text.replace("'new_selection_count':0", "'new_selection_count':1")
text=text.replace("'second_question_executed':False", "'second_question_executed':True,'third_question_executed':False,'fresh_retrieval_package_count':3")
text=text.replace("    store=AppendOnlyStore(EXEC)\n    if (EXEC/'EXECUTION_STATUS.json').exists()", "    from second import validate_execution_binding\n    validate_execution_binding()\n    store=AppendOnlyStore(EXEC)\n    if (EXEC/'EXECUTION_STATUS.json').exists()")
text=text.replace("Natural-only RGB Pilot Resume r003", "Natural-only RGB Pilot Second Formal Cluster r001")
text=text.replace("No second question or retrieval was run.", "Second question uses fresh retrieval packages. No third question was executed. First-cluster human correctness review remains pending.")
text=text.replace('Natural_Only_RGB_First_Formal_Cluster_Resume_r003_Return_To_Chat.zip','Natural_Only_RGB_Second_Formal_Cluster_r001_Return_To_Chat.zip')
text=text.replace("'prepare':prepare,", '')
# The accepted worker completion marker belongs inside the sealed artifact set.
text=text.replace("    seal()\n    if (EXEC/'USE_FILE_TRANSPORT.json').exists():store.write_json('TRANSPORT_STOP.json',{'stop':True,'timestamp_utc':now()})", "    if (EXEC/'USE_FILE_TRANSPORT.json').exists():store.write_json('TRANSPORT_STOP.json',{'stop':True,'timestamp_utc':now()})\n    seal()")
with (HERE/'runner.py').open('x',encoding='utf-8',newline='\n') as f:f.write(text)
with (HERE/'RUNNER_DIFF.patch').open('x',encoding='utf-8') as f:f.write(''.join(difflib.unified_diff(source.splitlines(True),text.splitlines(True),fromfile='accepted_r003/resume.py',tofile='second_r001/runner.py')))
worker=(FIRST/'r003/network_worker.py').read_text().replace('import resume as r','import runner as r')
with (HERE/'network_worker.py').open('x',encoding='utf-8') as f:f.write(worker)
