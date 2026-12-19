/** Campus demonstration only. Every edge in the four-floor sample is bidirectional. */
export function shortestRoute(building, start, end, mode = 'any') {
  if (!['any', 'elevator', 'stairs'].includes(mode)) throw new Error('未知通行方式')
  const nodes = new Map(building.floors.flatMap(f => f.nodes.map(n => [n.id, n])))
  if (!nodes.has(start) || !nodes.has(end)) throw new Error('未知节点')
  const adjacent = new Map(Array.from(nodes.keys(), id => [id, []]))
  for (const e of building.edges) {
    if (![e.timeCost, e.distance].every(v => Number.isFinite(v) && v >= 0)) throw new Error('无效边权')
    if (!nodes.has(e.fromNodeId) || !nodes.has(e.toNodeId)) throw new Error('未知端点')
    if (mode !== 'any' && e.edgeType !== 'WALK' && mode.toUpperCase() !== e.edgeType) continue
    adjacent.get(e.fromNodeId).push([e.toNodeId, e])
    adjacent.get(e.toNodeId).push([e.fromNodeId, e])
  }
  // The graph has 34 vertices. A linear minimum scan keeps the route trace easy to follow.
  const unvisited = new Set(nodes.keys())
  const distance = new Map([[start, 0]])
  const previous = new Map()
  while (unvisited.size) {
    let current = null, best = Infinity
    for (const id of unvisited) {
      if (distance.get(id) < best) { current = id; best = distance.get(id) }
    }
    if (current === null) return null
    if (current === end) break
    unvisited.delete(current)
    for (const [other, edge] of adjacent.get(current)) {
      const next = best + edge.timeCost
      if (unvisited.has(other) && next < (distance.get(other) ?? Infinity)) {
        distance.set(other, next)
        previous.set(other, { current, edge })
      }
    }
  }
  const path = [nodes.get(end)], legs = []
  for (let to = end; to !== start;) {
    const {current, edge} = previous.get(to)
    legs.unshift(edge)
    path.unshift(nodes.get(current))
    to = current
  }
  return { path, legs, seconds: distance.get(end), meters: legs.reduce((a, x) => a + x.distance, 0) }
}
