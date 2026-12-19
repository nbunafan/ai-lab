"""Reproducible evaluation on synthetic questions kept separate from training and tuning."""
from dataclasses import asdict
from pathlib import Path
import json
import platform
from importlib.metadata import version
from sklearn.metrics import f1_score
from .models_engine import LocalModels
from .desk.engine import Desk,cases
from .desk.knowledge import BY_ID, TEAMS
from .waypoint.intent import Planner

ROOT=Path(__file__).parent
QUERIES=[
    ("给小学生找个能边玩边学的地方","亲子"),("带娃做科学实验看看星星","亲子"),
    ("想一个人看会儿书，坐在窗边发呆","休闲"),("和老朋友一块儿坐坐，慢点走","休闲"),
    ("想尝本地小吃和点心","美食"),("出发前不吃饭，靠一路的小摊填饱肚子","美食"),
    ("喜欢水边栈道和野生动物","自然"),("沿湖散步顺便看晚霞","自然"),
    ("想了解旧城区的建筑变迁","人文"),("想去听历史故事，看看艺术展","人文"),
    ("准备带上相机，想拍一组市井照片","摄影"),("适合街拍的地点有哪些","摄影"),
    ("想亲手做一只陶碗","手作"),("今天想体验刻印明信片","手作"),
]


def rate(n,d):
    return round(n/d,4) if d else None


def measure(desk):
    rows=[]
    for text,card in cases("test"):
        result=desk.analyze(text)
        rows.append(dict(text=text,expected=card,group=result["group"],
                         lexical=result["lexical_top"],dense=result["dense_top"],
                         ranked=[c["id"] for c in result["top"]],
                         accepted=result["suggestion"] is not None,reason=result["reasons"]))
    known=[r for r in rows if r["expected"] in BY_ID]
    other=[r for r in rows if r["expected"]=="OUT"]
    allowed=[r for r in rows if r["accepted"]]
    y=[BY_ID[r["expected"]].group for r in known]
    pred=[r["group"] for r in known]
    hit=sum(r["expected"]==r["ranked"][0] for r in known)
    hit3=sum(r["expected"] in r["ranked"] for r in known)
    ok=sum(r["expected"]==r["ranked"][0] and not BY_ID[r["expected"]].manual for r in allowed)
    return dict(gate=asdict(desk.gate),calibration=desk.tuning,known=len(known),unknown=len(other),
                team_correct=sum(a==b for a,b in zip(y,pred)),
                team_macro_f1=round(float(f1_score(y,pred,labels=list(TEAMS),average="macro",zero_division=0)),4),
                lexical_top1=sum(r["expected"]==r["lexical"] for r in known),
                dense_top1=sum(r["expected"]==r["dense"] for r in known) if desk.encoder else None,
                top1=hit,top3=hit3,drafts=len(allowed),drafts_correct=ok,
                draft_precision=rate(ok,len(allowed)),coverage=rate(len(allowed),len(rows)),
                unknown_held=sum(not r["accepted"] for r in other),rows=rows)


def run():
    splits=[{t for t,c in cases(s)} for s in ("train","validation","test")]
    assert sum(map(len,splits))==len(set.union(*splits))==165
    models=LocalModels()
    if not models.encoder or not models.use_llm:
        raise RuntimeError("Install both local models before reproducing this report.")
    baseline=LocalModels(folder=ROOT/".local"/"no-model",use_llm=False)
    experiment=dict(train=len(splits[0]),validation=len(splits[1]),test=len(splits[2]),
                    settings={"python":platform.python_version(),**{k:version(k) for k in
                              ("numpy","scikit-learn","onnxruntime","llama-cpp-python","tokenizers")}},
                    hybrid=measure(Desk(models)),lexical=measure(Desk(baseline)))
    main,control=Planner(models),Planner(baseline)
    settings=dict(start="09:30",minutes=270,pace="自动",budget=120,indoor=False,required=[],excluded=[])
    categories=[]
    for text,label in QUERIES:
        intent,_=main.interpret(text,settings)
        if not intent["llm"]:
            raise RuntimeError("Qwen failed to produce a constrained response")
        no_llm,_=control.interpret(text,settings)
        categories.append(dict(text=text,label=label,qwen=intent["llm"]["theme"],joint=intent["theme"],rules=no_llm["theme"]))
    experiment["travel"]={"n":len(categories),"rows":categories,**{
        k:sum(r[k]==r["label"] for r in categories) for k in ("qwen","joint","rules")}}
    models.close()
    (ROOT/"reports").mkdir(exist_ok=True)
    (ROOT/"reports"/"evaluation.json").write_text(json.dumps(experiment,ensure_ascii=False,indent=2)+"\n","utf8",newline="\n")
    for k in ("hybrid","lexical","travel"):
        print(k,{key:val for key,val in experiment[k].items() if key!="rows"})


if __name__=="__main__":
    run()
