import test from 'node:test'
import assert from 'node:assert/strict'
import {getIndoorBuildingModel} from '../src/data/indoorModels.ts'
import {shortestRoute} from '../src/routing.mjs'

const building=getIndoorBuildingModel(1)
const ids=building.floors.flatMap(f=>f.nodes.map(n=>n.id))
test('four floors and unique IDs',()=>{
  assert.equal(building.floors.length,4)
  assert.equal(new Set(ids).size,34)
  assert.equal(building.edges.length,42)
  assert.throws(()=>shortestRoute(building,0,10010))
})
test('no lift and no stairs means no cross-floor route',()=>{
  const noTransfers={...building,edges:building.edges.filter(e=>e.edgeType==='WALK')}
  assert.equal(shortestRoute(noTransfers,10001,10030),null)
})

for(const mode of ['any','stairs','elevator']){
  test(mode + ' – Dijkstra against Floyd–Warshall for every ordered pair',()=>{
    const d=ids.map(a=>ids.map(b=>a===b?0:Infinity))
    for(const edge of building.edges){
      if(mode!=='any' && edge.edgeType!=='WALK' && edge.edgeType.toLowerCase()!==mode)continue
      const i=ids.indexOf(edge.fromNodeId), j=ids.indexOf(edge.toNodeId)
      d[i][j]=d[j][i]=Math.min(d[i][j],edge.timeCost)
    }
    const n=ids.length
    for(let k=0;k<n;k++)for(let i=0;i<n;i++)for(let j=0;j<n;j++)
      d[i][j]=Math.min(d[i][j],d[i][k]+d[k][j])
    for(const [i,source] of ids.entries())for(const [j,target] of ids.entries()){
      const trace=shortestRoute(building,source,target,mode)
      assert.equal(trace?.seconds??Infinity,d[i][j])
      if(!trace)continue
      assert.equal(trace.path[0].id,source)
      assert.equal(trace.path.at(-1).id,target)
      assert.equal(trace.path.length,trace.legs.length+1)
      assert.equal(trace.seconds,trace.legs.reduce((t,e)=>t+e.timeCost,0))
      for(const [idx,e] of trace.legs.entries()){
        if(mode!=='any')assert.ok(['WALK',mode.toUpperCase()].includes(e.edgeType))
        assert.deepEqual([trace.path[idx].id,trace.path[idx+1].id].sort(),[e.fromNodeId,e.toNodeId].sort())
      }
    }
  })
}
