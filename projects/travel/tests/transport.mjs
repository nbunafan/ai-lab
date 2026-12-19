// These adapters return only in-memory fixtures. No browser or API key is needed.
export const network = { calls: [], failed: new Set() }
const a = { id:'L', name:'图书馆', location:'101.5,35.5' }
function record(source){
  network.calls.push(source)
  if(network.failed.has(source))throw new Error(source + ' unavailable')
}
export default {
  async get(path) {
    if(path !== '/api/destination/search') throw new Error('unexpected request')
    record('destination')
    return {data:[{name:'展馆', destinationId:31}, {name:'展馆',destinationId:31}]}
  }
}
export async function amapWebService(path) {
  if(path === '/v3/place/text'){
    record('place')
    return {pois:[a,a,{name:'坐标无效',location:'invalid'}]}
  }
  if(path === '/v3/assistant/inputtips'){
    record('tips')
    return {tips:[a,{name:'咖啡馆',id:'C',location:'101.55,35.6'}]}
  }
  throw new Error('unexpected external service')
}
