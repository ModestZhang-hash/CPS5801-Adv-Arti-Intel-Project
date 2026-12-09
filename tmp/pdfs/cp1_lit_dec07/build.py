from pathlib import Path
from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen.canvas import Canvas
from reportlab.platypus import Paragraph
from xml.sax.saxutils import escape

out=Path('reports/CP1_Literature_Review_EN.pdf')
c=Canvas(str(out),pagesize=letter)
c.setTitle('Literature Review: False Consensus in Retrieval-Augmented Question Answering')
c.setAuthor('Xiaoqian Zhang and Yue Hou')
for family,file in [('Georgia','georgia'),('Georgia-B','georgiab'),('Georgia-I','georgiai'),('Calibri','calibri'),('Calibri-B','calibrib')]:
    pdfmetrics.registerFont(TTFont(family,'C:/Windows/Fonts/'+file+'.ttf'))
pdfmetrics.registerFontFamily('Georgia',normal='Georgia',bold='Georgia-B',italic='Georgia-I')
ink='#20282E'
accent='#245661'
muted='#52646C'
x=54
width=504
sizes={'body':('Georgia',11.7,18.2,11,ink),'title':('Georgia-B',23,27,10,ink),'head':('Georgia-B',16,20,10,ink),'sub':('Calibri-B',13,15.5,4,accent),'by':('Calibri',11,14,17,muted),'ref':('Calibri',10.5,13,6,ink)}
def para(s,style='body'):
    global y
    name,size,leading,gap,color=sizes[style]
    p=Paragraph(s,ParagraphStyle(style,fontName=name,fontSize=size,leading=leading,textColor=colors.HexColor(color),splitLongWords=False))
    _,height=p.wrap(width,1000)
    y-=height
    p.drawOn(c,x,y)
    y-=gap
def begin(n):
    global y
    c.setFillColor(colors.HexColor(accent))
    c.setFont('Calibri-B',10)
    c.drawString(x,752,'CPS 5801   /   ADVANCED ARTIFICIAL INTELLIGENCE')
    c.drawRightString(558,752,'CP1   /   LITERATURE REVIEW')
    c.setStrokeColor(colors.HexColor('#A1B3B6'))
    c.line(x,743,558,743)
    c.setFont('Calibri',9.5)
    c.setFillColor(colors.HexColor(muted))
    c.drawString(x,30,'Xiaoqian Zhang and Yue Hou   ·   Wenzhou-Kean University')
    c.drawRightString(558,30,f'{n} / 4')
    y=721
def end():
    print('last text bottom',round(y+6))
    if y<40: raise ValueError('Text exceeds page')
    c.showPage()

begin(1)
para('False consensus in retrieval-augmented question answering','title')
para('1365436 Xiaoqian Zhang  ·  1365429 Yue Hou  ·  Wenzhou-Kean University','by')
para('An announcement naming a new head coach answers a question about the appointment. Years later, the same announcement can surface when someone asks who holds the job now. Three language-model agents may cite it and give the same name. To evaluate their agreement, a reader needs to know what the passage establishes, who held the post at the requested time, and which agents cited the earlier account. Those questions motivate Checkpoint 1 (CP1). The ten studies reviewed here come from the project proposal and final report [11, 12].')
para('What can a retrieved passage establish?','head')
para('Lewis et al. [1] coupled a sequence-to-sequence generator with a dense retriever over Wikipedia. Their model retrieved passages for a question and combined the probabilities of answers conditioned on those passages. Access to external text improved performance on open-domain question answering. A retriever can therefore supply facts missing from a model’s parameters. Its relevance score, however, gives no indication that an appointment remained in force on a later date.')
para('Chen et al. [2] tested four abilities in their Retrieval-Augmented Generation Benchmark (RGB). They varied the documents to see whether a generator could ignore irrelevant text, decline to answer without sufficient evidence, combine information across documents, and resist counterfactual content. Models struggled to reject unanswerable questions and could be misled by false passages. CP1 drew its questions from RGB. A previously accurate passage poses a different difficulty from a fabricated one because the reader must identify the date for which its claim holds.')
para('Two evaluation methods in the proposal make the passage-to-answer relationship explicit. RAGAS splits an answer into statements and prompts a model to judge which follow from the supplied context [3]. ALCE uses an entailment model to test whether cited passages jointly support a statement and whether individual citations contribute support [4]. It also evaluates answer correctness separately. Both methods help locate unsupported claims within a response. For a majority answer, pooling all citations would obscure which agent saw which passage. A reviewer could mistakenly credit one answer with support that only another agent received.')
end()

begin(2)
para('What does agreement tell us about error?','head')
para('Wang et al. [5] used agreement to choose an answer. Their self-consistency procedure sampled several reasoning paths for the same question and selected the final answer that occurred most often. It improved accuracy on arithmetic and commonsense reasoning benchmarks. That gain describes the performance of an aggregation rule across questions. It leaves open whether several paths reached a particular answer because they solved the problem or because they shared a mistaken premise.')
para('Manakul et al. [6] used repeated sampling for a different purpose in SelfCheckGPT. They compared sentences in a generated passage with additional passages sampled from the same model for the same prompt. Disagreement supplied a signal of likely factual error, which they tested against human judgments about sentences in GPT-3 biographies of people from WikiBio. A model that consistently repeats an outdated name offers little disagreement for such a check to detect. CP1 also uses one model, but varies the passages each agent receives and grades the resulting majority against a separately verified reference. That reference makes a consistently repeated error visible.')
para('Kim et al. [7] measured shared error directly. On multiple-choice tasks, they selected questions on which a pair of models both erred and counted how often the two chose the same distractor. On one leaderboard, pairs agreed on about 60% of their joint errors. Their denominator matters. A reader who already has two wrong answers learns how often they coincide. A reader facing a majority vote starts from agreement and asks how often that agreed answer is wrong. Answering the second question requires keeping the correct majorities in the denominator and grouping equivalent free-text answers before checking truth.')
para('How conflicting passages change an answer','sub')
para('Xie et al. [8] first elicited a model’s answer, then supplied texts supporting that answer or a competing one. Varying the order and quantity of evidence exposed how a model chose between the two. Coherent contrary evidence could shift its answer, while a mixture that also supported its original answer often favored the original belief. This controlled comparison lends weight to an evidential explanation because the researchers changed the input. In an ordinary retrieval run, a citation to a superseded claim documents what the agent saw and repeated. Whether it would have given a different answer with different passages remains an open question.')
end()

begin(3)
para('When does a passage become stale?','head')
para('Vu et al. [9] designed FreshQA around questions whose answers change at different rates, along with questions that contain false premises. Their FreshPrompt method incorporated recent search results into the prompt and improved factual accuracy over answering without search. This design captures the benefit of retrieving fresh information. It also shows why references for changing facts need a date. A historical question about a completed event can retain the same correct answer long after a present-tense question about the same person requires an update.')
para('Ouyang et al. [10] brought the old evidence itself into the experiment. Their HoH benchmark used revisions of Wikipedia to pair earlier and current facts with passages supporting each version. Generators performed worse when retrieved evidence included both versions than when it contained the current relevant evidence alone. HoH offers the closest temporal comparison to CP1 because it identifies a superseded claim and tests a generator under different evidence conditions. The outcome still belongs to one response. It leaves unresolved how often separately retrieved answers converge on the same earlier state and whether each member of that majority cites it.')
para('Research gap and CP1’s design','head')
para('The gap lies between three measurements. A citation score can identify which passage supports a sentence [4]. Error overlap measures how often two wrong answers coincide [7]. A temporal benchmark can establish that two sources describe different states [10]. CP1 brings these measurements to bear on a single question. When at least two agents give equivalent answers under natural retrieval, how often is their answer wrong at the target time, and which majority members cite evidence documenting the superseded state?')
para('The proposal [11] framed this as a broader problem of detecting retrieval-related false consensus and proposed an evidence-aware detector and matched evidence interventions. The completed study [12] addressed the observational question on 21 update-sensitive and 20 fixed historical questions. Three noncommunicating instances of GPT-4.1 mini each received five passages drawn separately from the same top-20 retrieval pool. Draws could overlap. Present-state questions had a fixed reference instant on October 3, 2026 (UTC). Historical questions retained the date or event in the question. The agents could not see the verified reference. This separation lets the reviewer distinguish a correct majority with weak support from a majority that asserts a materially false claim. A valid abstention contributes no vote for a substantive answer.')
end()

sizes['body']=('Georgia',11.4,16.5,9,ink)
begin(4)
para('What the combined evaluation reveals','head')
para('CP1’s contribution is to link a majority judgment to the evidence trail of each member [12]. At least two of three agents had to make materially equivalent claims. The review checked the majority against the frozen reference, assessed each answer against its own passages, and traced whether each member cited and reproduced a documented earlier state. A passage qualified as stale when an authoritative record established that the state had changed. Publication age alone could not settle that judgment.')
para('Four of 39 substantive majorities were materially wrong (10.26%). All four occurred among the 20 update-sensitive majorities. All 19 historical majorities were correct. Every member of those four wrong majorities cited the superseded state it repeated. Two other questions with documented stale evidence had correct majorities. These cases show why a stale passage and a false majority need separate labels. In the Virginia Tech case, all three agents named Brent Pry. The reference identified James Franklin, and the reports of Pry’s appointment did not establish continued tenure. Reviewers agreed on only 12 of 22 judgments of support from an agent’s own evidence in the eight-question blind audit before adjudication. These limits matter when interpreting individual cases. Establishing whether the stale passages caused the shared errors would require changing the evidence for the same questions [12].')
para('References','sub')
refs=[
('P. Lewis et al.','Retrieval-Augmented Generation for Knowledge-Intensive NLP Tasks.','NeurIPS, 2020.','https://papers.neurips.cc/paper/2020/hash/6b493230205f780e1bc26945df7481e5-Abstract.html'),
('J. Chen, H. Lin, X. Han, and L. Sun.','Benchmarking Large Language Models in Retrieval-Augmented Generation.','AAAI, 2024.','https://doi.org/10.1609/aaai.v38i16.29728'),
('S. Es, J. James, L. Espinosa Anke, and S. Schockaert.','RAGAS: Automated Evaluation of Retrieval Augmented Generation.','EACL System Demonstrations, 2024.','https://aclanthology.org/2024.eacl-demo.16/'),
('T. Gao, H. Yen, J. Yu, and D. Chen.','Enabling Large Language Models to Generate Text with Citations.','EMNLP, 2023.','https://aclanthology.org/2023.emnlp-main.398/'),
('X. Wang et al.','Self-Consistency Improves Chain of Thought Reasoning in Language Models.','ICLR, 2023.','https://openreview.net/forum?id=1PL1NIMMrw'),
('P. Manakul, A. Liusie, and M. J. F. Gales.','SelfCheckGPT: Zero-Resource Black-Box Hallucination Detection for Generative Large Language Models.','EMNLP, 2023.','https://aclanthology.org/2023.emnlp-main.557/'),
('E. M. Kim, A. Garg, K. Peng, and N. Garg.','Correlated Errors in Large Language Models.','ICML, 2025.','https://proceedings.mlr.press/v267/kim25e.html'),
('J. Xie, K. Zhang, J. Chen, R. Lou, and Y. Su.','Adaptive Chameleon or Stubborn Sloth: Revealing the Behavior of Large Language Models in Knowledge Conflicts.','ICLR, 2024.','https://proceedings.iclr.cc/paper_files/paper/2024/file/99261adc8a6356b38bcf999bba9a26dc-Paper-Conference.pdf'),
('T. Vu et al.','FreshLLMs: Refreshing Large Language Models with Search Engine Augmentation.','Findings of ACL, 2024.','https://aclanthology.org/2024.findings-acl.813/'),
('J. Ouyang et al.','HoH: A Dynamic Benchmark for Evaluating the Impact of Outdated Information on Retrieval-Augmented Generation.','ACL, 2025.','https://aclanthology.org/2025.acl-long.301/'),
('X. Zhang.','Detecting Retrieval-Induced False Consensus in Multi-Agent RAG Systems.','Pilot-ready revised research proposal, CPS 5801, Wenzhou-Kean University, 2026.',None),
('X. Zhang.','Staleness-Associated False Consensus in Homogeneous Retrieval-Augmented Question Answering.','CP1 academic report, revision 004, Wenzhou-Kean University, 2026.',None)]
for i,(author,title,venue,url) in enumerate(refs,1):
    linked=f'<a href="{url}" color="{accent}">{escape(title)}</a>' if url else escape(title)
    para(f'[{i}]  {author} {linked} {venue}','ref')
end()
c.save()

