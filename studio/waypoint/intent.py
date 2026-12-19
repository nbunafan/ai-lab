"""Preferences are soft. Changes to hard constraints must be traceable to user input."""
import re
from dataclasses import asdict
from functools import lru_cache
import numpy as np
from .catalog import INDEX, SITES, THEMES, PACES, at, clock
from .solver import Limits, solve

SCHEMA = {"type":"object", "properties":{
    "theme":{"type":"string","enum":list(THEMES)},
    "pace":{"type":"string","enum":list(PACES)}},
    "required":["theme","pace"],"additionalProperties":False}
PROMPT = ("根据出游需求提取主要主题theme（人文、自然、亲子、休闲、美食、手作、摄影）"
          "和节奏pace（轻松、常规、紧凑）。未指定节奏选常规。只输出JSON。")
PATTERNS = {
    "人文": "古建|历史|博物|文化|文艺|画展|艺术|人文|展览",
    "自然": "公园|自然|风景|树|鸟|湿地|户外|湖景|日落|落日",
    "亲子": "亲子|孩子|小朋友|带娃|儿童|科普|天文|科学",
    "休闲": "休息|放空|发呆|读书|休闲|安静|散心|坐坐|约会|聊天",
    "美食": "吃|美食|餐|茶|咖啡|品尝|小吃|尝尝",
    "手作": "陶|手工|手作|亲手|自己做|体验制作|版画|动手",
    "摄影": "拍|摄影|出片|相机|镜头|街景",
}
DIGITS = dict(zip("零一二三四五六七八九",range(10))) | {"两":2}
NUMBERS = r"([0-9]+|[零一二两三四五六七八九十百]+)"


def number(text):
    if text.isdigit():
        return int(text)
    cur, total = 0, 0
    for ch in text:
        if ch in "十百":
            total += (cur or 1) * (100 if ch == "百" else 10)
            cur = 0
        else:
            cur = DIGITS[ch]
    return total + cur


def read_limits(text, base, pace):
    prompt = re.sub(r"\s+", "", text.replace("：",":"))
    budget, minutes, start = base["budget"], base["minutes"], at(base["start"])
    req, ban = set(base["required"]), set(base["excluded"])
    indoor = base["indoor"]
    changed = []
    for pattern in (NUMBERS+r"(?:块钱?|元)", r"(?:预算|最多花|花费上限)(?:不超[过]?|改成|调到|为|只有|是|控制在)?"+NUMBERS):
        matches = re.findall(pattern, prompt)
        if matches:
            budget = number(matches[-1])
            changed.append(f"预算{budget}元")
            break
    m = re.search(NUMBERS+r"个?(?:小时|钟头)(半)?",prompt)
    fraction = re.search(r"(\d+)\.(\d+)个?小时", prompt)
    exact = re.search(NUMBERS+r"分钟",prompt)
    if fraction or m or exact or "半小时" in prompt:
        if fraction:
            minutes = round(float(fraction[1]+"."+fraction[2])*60)
        elif m:
            minutes = number(m[1])*60+(30 if m[2] else 0)
            if exact and exact.start()==m.end():
                minutes += number(exact[1])
        elif "半小时" in prompt:
            minutes = 30
        else:
            minutes = number(exact[1])
        changed.append(f"总时长{minutes}分钟")
    start_match = re.search(r"(上午|下午|早上|傍晚)?"+NUMBERS+r"(?::(\d{2})|点(半)?)(?:出发|开始|到南门)",prompt)
    if start_match:
        h = number(start_match[2])
        if start_match[1] in ("下午","傍晚") and h < 12:
            h += 12
        start = at(f"{h}:{start_match[3] or (30 if start_match[4] else 0)}")
        changed.append(clock(start)+"出发")
    if re.search("允许室外|取消室内|可以去室外|不限制室内|雨停|室外也行",prompt):
        indoor = False
    elif re.search("下雨|雨天|只[去要逛看]?(?:在)?室内|不去室外|不要户外|避开室外",prompt):
        indoor = True
    if indoor != base["indoor"]:
        changed.append("只选室内景点" if indoor else "恢复室外景点")
    for s in SITES:
        escaped = re.escape(s.name)
        if re.search("(?:别去|跳过|绕开|排除|不去|去掉|取消|不要|避开|别安排|不想去)"+escaped,prompt):
            ban.add(s.id)
            req.discard(s.id)
            changed.append("排除"+s.name)
        elif re.search("(?:必去|想去|一定要?去|务必去|保留|加上|要去|必须去)"+escaped,prompt):
            req.add(s.id)
            ban.discard(s.id)
            changed.append("必去"+s.name)
    if not 30 <= minutes <= 600 or start < 360 or start+minutes > 1320:
        raise ValueError("时长需为30至600分钟，行程须在06:00至22:00之间。")
    if not 0 <= budget <= 5000:
        raise ValueError("预算需在0至5,000元之间。")
    if (req|ban) - INDEX.keys() or req & ban:
        raise ValueError("请检查必去和排除地点，两者不能重复。")
    return Limits(start,minutes,budget,pace,indoor,tuple(sorted(req)),tuple(sorted(ban))),changed


class Planner:
    def __init__(self, models):
        self.models = models
        self.vectors = None
        if models.encoder:
            self.vectors = models.encoder.encode([s.name+"，"+"、".join(s.themes)+"。"+s.detail for s in SITES])

    @lru_cache(maxsize=64)
    def _interpret(self,text):
        return self.models.constrained(PROMPT,text,SCHEMA)

    def interpret(self, text, base):
        llm = self._interpret(text) if self.models.use_llm else None
        if not isinstance(llm, dict) or llm.get("theme") not in THEMES or llm.get("pace") not in PACES:
            llm = None
        tags = [t for t,expr in PATTERNS.items() if re.search(expr,text)]
        if not tags and base.get("theme") and re.search("改|调|保留|排除|去掉|不去|缩短|延长|下雨|雨停", text):
            tags = [base["theme"]]
        primary = tags[0] if tags else (llm or {}).get("theme",base.get("theme") or "休闲")
        if llm and llm["theme"] in tags:
            primary = llm["theme"]
        pace = base.get("pace","自动")
        if pace == "自动":
            if re.search("慢|轻松|不赶|悠闲|少走|老人|别太累|不累|宽松|不想走|不走太远",text):
                pace = "轻松"
            elif re.search("紧凑|多跑|多逛|赶时间|尽可能多|特种兵",text):
                pace = "紧凑"
            else:
                pace = (llm or {}).get("pace","常规")
        limits,changes = read_limits(text,base,pace)
        return dict(theme=primary,tags=tags or [primary],llm=llm,changes=changes),limits

    def score(self, text, intent):
        sim = np.zeros(len(SITES))
        if self.vectors is not None:
            sim = self.vectors @ self.models.encoder.query(intent["theme"]+"。"+text)
        ranks = np.argsort(np.argsort(-sim,kind="stable"),kind="stable")
        candidates=[]
        for i,s in enumerate(SITES):
            match = intent["theme"] in s.themes
            related = bool(set(s.themes) & set(intent["tags"]))
            weight = 16 + (78 if match else 36 if related else 0)
            if self.vectors is not None:
                weight += (len(SITES)-int(ranks[i]))*4
            if s.name in text:
                weight += 70
            candidates.append({"id":s.id,"name":s.name,"weight":weight,
                               "similarity":round(float(sim[i]),4) if self.vectors is not None else None,
                               "match":match})
        return sorted(candidates,key=lambda x:-x["weight"])

    def events(self, text, base):
        yield "stage", {"step":1,"message":"提取主题、节奏与明确约束"}
        intent,limits = self.interpret(text,base)
        engine = "Qwen3 + 规则" if intent["llm"] else "规则解析"
        yield "stage", {"step":2,"message":f"{engine} · {intent['theme']} · {limits.pace}"}
        candidates = self.score(text,intent)
        search = "BGE语义检索" if self.vectors is not None else "标签检索"
        yield "stage", {"step":3,"message":f"{search} · {len(candidates)}个候选地点"}
        scores = {c["id"]:c["weight"] for c in candidates}
        plan = solve(limits,scores)
        yield "stage", {"step":4,"message":f"检查{plan['states']}个状态 · "+("路线复核通过" if plan["ok"] else "条件冲突")}
        settings=asdict(limits)
        settings["start"]=clock(limits.start)
        settings["theme"]=intent["theme"]
        yield "result", dict(query=text, settings=settings, intent=intent, engine=engine,
                             retrieval=search, candidates=candidates, plan=plan)
