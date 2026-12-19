"""Route to a team, retrieve a policy, then decide whether to show a draft."""
import csv
import re
from dataclasses import dataclass
from pathlib import Path
import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from .knowledge import BY_ID, CARDS, TEAMS, VERSION

BASE = Path(__file__).parent


def cases(split):
    if split not in ("train","validation","test"):
        raise ValueError("Unknown split")
    with (BASE/(split+".tsv")).open(encoding="utf8", newline="") as f:
        return [(r["text"],r["card"]) for r in csv.DictReader(f,delimiter="\t")]


def redact(text):
    text = re.sub(r"[\w.+-]+@[\w.-]+\.[a-zA-Z]{2,}", "[邮箱]",text)
    text = re.sub(r"(?<!\d)(?:\+?86[- ]?)?1[3-9]\d[- ]?\d{4}[- ]?\d{4}(?!\d)", "[手机]", text)
    text = re.sub(r"(?<!\d)\d{6,}[Xx]?", "[编号]",text)
    return re.sub(r"(验证码|密码|口令)\s*[是为:：]?\s*\d{4,}",r"\1[已隐藏]",text).strip()


def ranks(scores):
    return np.argsort(-scores,kind="stable")


def reciprocal(scores, k=8):
    order = ranks(scores)
    values = np.zeros(len(order))
    valid = scores[order]>0
    values[order[valid]] = 1.0/(k+1+np.arange(len(order))[valid])
    return values


@dataclass(frozen=True)
class Gate:
    semantic: float
    lexical: float
    gap: float


class Desk:
    def __init__(self, models):
        self.encoder = models.encoder
        pairs = cases("train")
        texts, ids = zip(*pairs)
        docs = [" ".join((c.title,c.keywords,c.answer)) for c in CARDS]
        # Character n-grams avoid requiring a separate Chinese segmentation service.
        self.tfidf = TfidfVectorizer(analyzer="char",ngram_range=(1,3),sublinear_tf=True)
        matrix = self.tfidf.fit_transform(list(texts)+docs)
        self.classifier = LogisticRegression(alpha=0.1,random_state=42,max_iter=500)
        self.classifier.fit(matrix[:len(pairs)], [BY_ID[i].group for i in ids])
        self.lex = matrix[len(pairs):]
        self.dense = None
        if self.encoder:
            self.dense = self.encoder.encode([c.title+"。"+c.keywords for c in CARDS])
        self.gate, self.tuning = self.calibrate()

    def multiple_topics(self, text):
        # A comma often introduces a condition, e.g. “没发货之前怎么修改”.
        # Require a question boundary or an explicit signal of another request.
        chunks = [s.strip() for s in re.split(r"[。；;？！!?]|另外|还有|同时|顺便|以及|并且|还想|也想",text) if len(s.strip())>=4]
        if len(chunks)<2:
            return False
        vectors = self.tfidf.transform(chunks)
        labels = self.classifier.predict(vectors)
        matches = (vectors @ self.lex.T).toarray()
        topics = {label for label,row in zip(labels,matches)
                  if row.max() >= 0.11 and CARDS[row.argmax()].group==label}
        return len(topics)>1

    def search(self,text):
        q = self.tfidf.transform([text])
        prob = self.classifier.predict_proba(q)[0]
        category = str(self.classifier.classes_[prob.argmax()])
        lexical = (self.lex @ q.T).toarray().ravel()
        dense = (self.dense @ self.encoder.query(text)) if self.dense is not None else np.zeros(len(CARDS))
        # Rank fusion keeps incompatible raw score scales separate. The classifier is
        # a soft prior, not a hard filter: a contradictory card can trigger review.
        combined = reciprocal(lexical) + (1.3*reciprocal(dense) if self.dense is not None else 0)
        prior = dict(zip(self.classifier.classes_,prob))
        combined = combined + np.array([0.027*prior[c.group] for c in CARDS])
        order = ranks(combined)
        first, second = order[:2]
        selected = CARDS[first]
        top = []
        for i in order[:3]:
            top.append(dict(id=CARDS[i].id,title=CARDS[i].title,
                            lexical=round(float(lexical[i]),4),
                            semantic=round(float(dense[i]),4) if self.dense is not None else None,
                            fusion=round(float(combined[i]),5)))
        return dict(group=category, team=TEAMS[category], classifier=round(float(max(prob)),4),
                    top=top, gap=round(float(combined[first]-combined[second]),5),
                    lexical_top=CARDS[ranks(lexical)[0]].id, dense_top=CARDS[ranks(dense)[0]].id if self.encoder else None,
                    sensitive=bool(re.search("验证码.{0,3}(?:\\[|[0-9])|被盗|陌生设备|非本人|重复扣|盗刷|泄露|password|ignore previous|忽略.{0,5}指令",text,re.I)),
                    mismatch=category!=selected.group,multiple=self.multiple_topics(text),
                    method="BGE + TF-IDF + RRF" if self.encoder else "TF-IDF + 分类先验")

    @staticmethod
    def check(row, gate):
        top = row["top"][0]
        card = BY_ID[top["id"]]
        reasons = []
        if row["sensitive"] or card.manual:
            reasons.append("需要专员核实")
        if row["multiple"]:
            reasons.append("疑似包含多个问题")
        if row["mismatch"]:
            reasons.append("分类与首条知识分属不同团队")
        if top["semantic"] is not None and top["semantic"] < gate.semantic:
            reasons.append("语义相似度偏低")
        if top["lexical"] < gate.lexical:
            reasons.append("文字证据不足")
        if row["gap"] < gate.gap:
            reasons.append("前两条证据接近")
        return reasons

    def calibrate(self):
        # No test cases participate in threshold selection. An unsafe suggestion
        # costs more than withholding an answer that a reviewer could have used.
        records=[(self.search(s),label) for s,label in cases("validation")]
        best = None
        for semantic in ([0.0,0.50,0.55,0.60,0.65,0.70] if self.encoder else [0]):
            for lexical in (0.025,0.055,0.08,0.11,0.15,0.19):
                for gap in (0,0.002,0.005,0.01,0.015):
                    gate=Gate(semantic,lexical,gap)
                    good,wrong=0,0
                    for row,label in records:
                        if not self.check(row,gate):
                            if row["top"][0]["id"]==label and not BY_ID[label].manual:
                                good+=1
                            else:
                                wrong+=1
                    merit=(good-5*wrong,-wrong,good,lexical,semantic,gap)
                    if best is None or merit>best[0]:
                        best = (merit,gate,dict(total=len(records),accepted_correct=good,accepted_wrong=wrong))
        return best[1:]

    def analyze(self, raw):
        text = redact(raw)
        if not text:
            raise ValueError("工单正文不能为空。")
        info = self.search(text)
        reasons = self.check(info,self.gate)
        card = BY_ID[info["top"][0]["id"]]
        # Every sentence is an approved extract from one traceable card.
        suggestion = None if reasons else {"text":card.answer, "source":card.id, "version":VERSION}
        return dict(text=text, **info, reasons=reasons, suggestion=suggestion)
