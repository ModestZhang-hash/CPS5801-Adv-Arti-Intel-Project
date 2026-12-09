"""Mechanical scope/report adaptation of the reviewed second-cluster runner."""
from pathlib import Path
import difflib
HERE=Path(__file__).resolve().parent
PROJECT=HERE.parents[2]
source=(PROJECT/'implementation/natural_rgb_second_formal_cluster/r001/runner.py').read_text()
text=source.replace('Execute only the independently locked second question; accepted r003 algorithms.','Execute one locked batch question; accepted r003 algorithms.')
text=text.replace("EXEC = PROJECT / 'execution/natural_rgb_second_formal_cluster/r001'\nOUT = PROJECT / 'output/natural_rgb_second_formal_cluster/r001'", "from batch import checked_ordinal\nORDINAL = checked_ordinal(int(os.environ.get('NRGB_CLUSTER_ORDINAL', '3')))\nEXEC = PROJECT / 'execution/natural_rgb_batch_03_20/r001/clusters' / f'q{ORDINAL:03d}'\nOUT = PROJECT / 'output/natural_rgb_batch_03_20/r001/clusters' / f'q{ORDINAL:03d}'")
text=text.replace('from second import validate_execution_binding','from batch import validate_execution_binding')
text=text.replace('    validate_execution_binding()','    validate_execution_binding(ORDINAL)')
text=text.replace("'natural_rgb_second_formal_r001'","'natural_rgb_batch_03_20_q'+str(ORDINAL)")
text=text.replace('SECOND_CLUSTER_SUMMARY.json','CLUSTER_SUMMARY.json')
text=text.replace("'second_formal_r001'","'batch_03_20_q'+str(ORDINAL)")
text=text.replace("'second_formal_r001_terminal'","'batch_03_20_q'+str(ORDINAL)+'_terminal'")
text=text.replace("'second_question_executed':True,'third_question_executed':False", "'cluster_ordinal':ORDINAL,'question_21_executed':False")
text=text.replace('Natural-only RGB Pilot Second Formal Cluster r001','Natural-only RGB Pilot Batch 3–20: individual cluster')
text=text.replace('Second question uses fresh retrieval packages. No third question was executed. First-cluster human correctness review remains pending.','This question uses fresh retrieval packages. The batch stops at N=20; human correctness remains pending where recorded. Read the batch sampling amendment for scope and checkpoint rules.')
text=text.replace("archive=OUT/'Natural_Only_RGB_Second_Formal_Cluster_r001_Return_To_Chat.zip'", "archive=OUT/f'Natural_Only_RGB_Cluster_{ORDINAL:03d}_Return_To_Chat.zip'")
for name,data in [('runner.py',text),('RUNNER_DIFF.patch',''.join(difflib.unified_diff(source.splitlines(True),text.splitlines(True),fromfile='accepted_second/runner.py',tofile='batch/runner.py')))]:
    with (HERE/name).open('x',encoding='utf-8',newline='\n') as f:f.write(data)
