"""Synthetic scheduling exercise. One truck, one drone, a fixed customer order."""
from dataclasses import dataclass
from math import hypot, inf


@dataclass(frozen=True)
class Stop:
    name:str
    x:float
    y:float
    kg:float=0


@dataclass(frozen=True)
class Limits:
    truck_kmh:float=28
    drone_kmh:float=46
    capacity:float=2
    range_km:float=10
    launch:float=1
    recover:float=0.5
    service:float=2


@dataclass(frozen=True)
class Leg:
    start:int
    end:int
    delivery:int|None
    truck:float
    air:float
    minutes:float


EXAMPLE=(Stop("仓库",0,0),Stop("A",1,1,3.6),Stop("B",1,4,0.6),
         Stop("C",2,1,4),Stop("D",4,2,1.2),Stop("E",3,0,4),Stop("仓库",0,0))


def street(a,b):
    return abs(a.x-b.x)+abs(a.y-b.y)


def flight(a,b):
    return hypot(a.x-b.x,a.y-b.y)


def options(route, start, params):
    """A direct truck edge or a sortie serving one interior customer."""
    t=params
    end=start+1
    service=lambda j: t.service if j<len(route)-1 else 0
    direct=street(route[start],route[end])*60/t.truck_kmh
    yield Leg(start,end,None,direct,0,direct+service(end))
    for end in range(start+2,len(route)):
        for delivery in range(start+1,end):
            node=route[delivery]
            km=flight(route[start],node)+flight(node,route[end])
            if node.kg>t.capacity or km>t.range_km:
                continue
            truck_route=[route[i] for i in range(start,end+1) if i!=delivery]
            ground=sum(street(a,b) for a,b in zip(truck_route,truck_route[1:]))*60/t.truck_kmh
            ground+=t.service*(len(truck_route)-2)
            air=km*60/t.drone_kmh+t.service
            # Both vehicles must reach the same stop before recovery can start.
            duration=t.launch+max(ground,air)+t.recover+service(end)
            yield Leg(start,end,delivery,ground,air,duration)


def schedule(route,params=Limits()):
    if len(route)<2 or min(params.drone_kmh,params.truck_kmh)<=0:
        raise ValueError("At least two stops and positive speeds are required")
    if min(params.capacity,params.range_km,params.launch,params.recover,
           params.service,*(s.kg for s in route))<0:
        raise ValueError("Negative physical values")
    best=[0]+[inf]*(len(route)-1)
    prev={}
    for start in range(len(route)-1):
        for leg in options(route,start,params):
            arrival=best[start]+leg.minutes
            if arrival<best[leg.end]:
                best[leg.end]=arrival
                prev[leg.end]=leg
    route_legs=[]
    j=len(route)-1
    while j:
        leg=prev[j]
        route_legs.append(leg)
        j=leg.start
    return best[-1],route_legs[::-1]


if __name__=="__main__":
    base,_=schedule(EXAMPLE,Limits(range_km=0))
    total,legs=schedule(EXAMPLE)
    print(f"仅货车 {base:.2f} 分钟，车机协同 {total:.2f} 分钟")
    for leg in legs:
        label="货车行驶" if leg.delivery is None else "无人机服务 "+EXAMPLE[leg.delivery].name
        print(f"{EXAMPLE[leg.start].name} → {EXAMPLE[leg.end].name}  {label}  {leg.minutes:.2f} 分钟")
