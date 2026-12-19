"""Exact prize-collecting route optimization for a small single-day catalog."""
from dataclasses import dataclass
from math import inf
from .catalog import GATE, INDEX, clock, walk, distance, visit_minutes


@dataclass(frozen=True)
class Limits:
    start: int
    minutes: int
    budget: int
    pace: str
    indoor: bool
    required: tuple[str, ...]
    excluded: tuple[str, ...]


def replay(ids, limits, sites=INDEX):
    """Reconstruct the schedule independently from the DP predecessor chain."""
    if not ids or len(ids) != len(set(ids)):
        raise ValueError("行程为空或含重复景点。")
    if set(limits.required) - set(ids) or set(ids) & set(limits.excluded):
        raise ValueError("必去或排除的地点与路线冲突。")
    place, now = GATE, limits.start
    rows, cost, walking, waiting, metres = [], 0, 0, 0, 0
    for key in ids:
        s = sites[key]
        if limits.indoor and not s.indoor:
            raise ValueError("仅室内模式出现了室外景点。")
        leg = walk(place, s, limits.pace)
        arrive = now + leg
        enter = max(arrive, s.opens)
        now = enter + visit_minutes(s, limits.pace)
        if now > s.closes:
            raise ValueError("行程晚于闭馆时间。")
        cost += s.price
        metres += distance(place, s)
        waiting += enter - arrive
        walking += leg
        rows.append(dict(id=s.id, name=s.name, arrival=clock(arrive), entry=clock(enter),
                         leave=clock(now), walk=leg, wait=enter-arrive, price=s.price,
                         minutes=now-enter, indoor=s.indoor, detail=s.detail))
        place = s
    back = walk(place, GATE, limits.pace)
    finish = now + back
    if finish > limits.start + limits.minutes or cost > limits.budget:
        raise ValueError("超出返程时限或预算。")
    return dict(stops=rows, end=clock(finish), return_walk=back, total=finish-limits.start,
                walk=walking+back, wait=waiting, price=cost, meters=metres+distance(place, GATE))


def solve(limits, scores, catalog=INDEX):
    missing = set(limits.required) - set(catalog)
    if missing:
        raise ValueError("必去地点不存在。")
    sites = [s for s in catalog.values() if s.id not in limits.excluded and (s.indoor or not limits.indoor)]
    def impossible(reason, states=0):
        return {"ok": False, "reason": reason, "states": states}
    blocked = set(limits.required) - {s.id for s in sites}
    if blocked:
        names = "、".join(catalog[i].name for i in sorted(blocked))
        return impossible(f"{names}与当前筛选条件冲突。请取消必去、排除或仅室内条件。")
    minimum = sum(catalog[i].price for i in set(limits.required))
    if minimum > limits.budget:
        return impossible(f"必去地点合计{minimum}元，至少还需{minimum-limits.budget}元。可提高预算或减少必去地点。")
    n, deadline = len(sites), limits.start+limits.minutes
    required = sum(1<<i for i,s in enumerate(sites) if s.id in limits.required)
    # For a fixed (visited set, last stop), cost and prize are fixed. Waiting is
    # allowed. An earlier departure dominates any later departure from that state.
    dp = {(0,-1):limits.start}
    previous = {}
    amounts, reward = [0]*(1<<n), [0]*(1<<n)
    for mask in range(1,1<<n):
        low = mask & -mask
        site = sites[low.bit_length()-1]
        amounts[mask] = amounts[mask-low] + site.price
        reward[mask] = reward[mask-low] + int(scores[site.id])
    best_key = None
    best = (-inf,-inf,-inf)
    times = [[walk(a,b,limits.pace) for b in sites+[GATE]] for a in sites+[GATE]]
    stays = [visit_minutes(s,limits.pace) for s in sites]
    for mask in range(1<<n):
        if amounts[mask] > limits.budget:
            continue
        for last in range(-1,n):
            node = (mask,last)
            if node not in dp:
                continue
            depart = dp[node]
            finish = depart + times[last][-1]
            if mask and mask & required == required and finish <= deadline:
                merit = (reward[mask],-finish,-amounts[mask])
                if merit > best:
                    best, best_key = merit, node
            for nxt, s in enumerate(sites):
                if mask & 1<<nxt:
                    continue
                key = (mask | 1<<nxt,nxt)
                if amounts[key[0]] > limits.budget:
                    continue
                end = max(depart+times[last][nxt],s.opens)+stays[nxt]
                if end <= min(s.closes,deadline) and end < dp.get(key,inf):
                    dp[key],previous[key] = end,node
    if best_key is None:
        return impossible("在开放时间内无法按时逛完并回到南门。可延长时长、调整出发时间或减少必去点。",len(dp))
    path = []
    while best_key[0]:
        path.append(sites[best_key[1]].id)
        best_key = previous[best_key]
    result = replay(path[::-1], limits, catalog)
    if result["total"] != -best[1]-limits.start or result["price"] != -best[2]:
        raise RuntimeError("Solver and independent replay disagree")
    return {"ok": True, "states": len(dp), "score": best[0], **result}
