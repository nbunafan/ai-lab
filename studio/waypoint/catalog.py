"""A fictional walkable district. Coordinates are tens of metres from its NW corner."""
from dataclasses import dataclass
from math import hypot, ceil


@dataclass(frozen=True)
class Site:
    id: str
    name: str
    x: int
    y: int
    opens: int
    closes: int
    visit: int
    price: int
    indoor: bool
    themes: tuple[str, ...]
    detail: str


def at(clock: str) -> int:
    h, m = (int(p) for p in clock.split(":"))
    if not (0 <= h <= 23 and 0 <= m <= 59):
        raise ValueError("出发时刻应在00:00到23:59之间。")
    return 60 * h + m


def clock(minutes: int) -> str:
    return f"{minutes//60:02d}:{minutes%60:02d}"


SITES = (
    Site("gallery", "旧站美术馆", 24, 39, 570, 1010, 55, 25, True, ("人文","摄影"), "在旧车站参观当代画展，拍拱形穹顶和站台光影。"),
    Site("library", "湖畔书屋", 49, 88, 540, 1130, 35, 0, True, ("休闲","人文"), "靠窗读书，听雨，看湖景，适合安静休息。"),
    Site("park", "芦苇湿地", 131, 91, 430, 1100, 45, 0, False, ("自然","摄影"), "沿水边栈道散步，观鸟，傍晚拍落日和芦苇。"),
    Site("pottery", "青瓷工坊", 158, 53, 600, 1050, 75, 68, True, ("手作","亲子"), "教师指导体验拉坯、雕花与上釉，小朋友也能做杯子。"),
    Site("market", "东桥市集", 98, 28, 480, 870, 28, 18, False, ("美食","摄影"), "街边尝时令小吃，买面包和果汁，拍市井照片。"),
    Site("space", "星空剧场", 151, 17, 640, 1030, 50, 38, True, ("亲子","人文"), "看天文球幕电影，做科学实验，认识行星和星座。"),
    Site("tower", "砖塔庭院", 43, 15, 520, 980, 30, 10, False, ("人文","摄影"), "看老城砖塔、石刻和古建筑，听院落历史。"),
    Site("cafe", "河湾茶室", 111, 68, 645, 1200, 35, 26, True, ("美食","休闲"), "品茶，吃糕点和简餐，坐在河边放空聊天。"),
    Site("garden", "银杏小径", 15, 72, 450, 1120, 25, 0, False, ("自然","休闲"), "树荫下慢走，在草坪野餐，赏秋叶。"),
    Site("print", "木版印社", 78, 53, 570, 1000, 40, 32, True, ("手作","人文"), "学习传统版画的套色技法，亲手印一张明信片。"),
)
GATE = Site("gate", "南门", 81, 102, 0, 1440, 0, 0, False, (), "出发和返程")
INDEX = {s.id:s for s in SITES}
THEMES = ("人文","自然","亲子","休闲","美食","手作","摄影")
PACES = ("轻松","常规","紧凑")


def distance(a, b):
    # A synthetic street-layout factor, not a navigation service.
    return round(hypot(a.x - b.x, a.y - b.y) * 10 * 1.22)


def walk(a, b, pace):
    return ceil(distance(a,b) / {"轻松":55, "常规":70, "紧凑":82}[pace])


def visit_minutes(site, pace):
    return ceil(site.visit * {"轻松":1.20, "常规":1, "紧凑":0.9}[pace])
