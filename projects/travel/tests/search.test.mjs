import test from 'node:test'
import assert from 'node:assert/strict'
import {registerHooks} from 'node:module'
import {network} from './transport.mjs'

const source = new URL('../excerpts/src/services/routePlanner.ts', import.meta.url)
const hooks = registerHooks({
  resolve(specifier,ctx,next){
    if(ctx.parentURL === source.href && ['./http','./amap'].includes(specifier))
      return {url:new URL('./transport.mjs',import.meta.url).href,shortCircuit:true}
    return next(specifier,ctx)
  }
})
const {searchPOI} = await import(source.href)
hooks.deregister()

async function search(failed=[],options={}){
  network.failed=new Set(failed)
  network.calls.length=0
  const results=await searchPOI({keyword:'馆',useBackend:true,...options})
  return results.map(x=>x.name)
}
test('identical entries are collapsed, malformed places removed',async()=>{
  assert.deepEqual(await search(),['展馆','图书馆','咖啡馆'])
  assert.deepEqual(network.calls.sort(),['destination','place','tips'])
})
test('a failed destination call leaves map services available',async()=>{
  assert.deepEqual(await search(['destination']),['图书馆','咖啡馆'])
})
test('tips survive a failed place lookup and the reverse',async()=>{
  assert.deepEqual(await search(['place']),['展馆','图书馆','咖啡馆'])
  assert.deepEqual(await search(['tips']),['展馆','图书馆'])
})
test('both map requests fail, then all providers fail',async()=>{
  assert.deepEqual(await search(['tips','place']),['展馆'])
  assert.deepEqual(await search(['tips','place','destination']),[])
})
test('backend opt-out and a blank term skip unnecessary calls',async()=>{
  assert.deepEqual(await search([],{useBackend:false}),['图书馆','咖啡馆'])
  assert.deepEqual(network.calls.sort(),['place','tips'])
  assert.deepEqual(await search([],{keyword:'  '}),[])
  assert.deepEqual(network.calls,[])
})
test('an in-campus location may return a destination without sending requests',async()=>{
  assert.deepEqual(await search([],{currentLat:31.02,currentLng:121.43}),['馆'])
  assert.deepEqual(network.calls,[])
})
