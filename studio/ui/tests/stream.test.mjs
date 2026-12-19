import {test} from 'node:test'
import assert from 'node:assert/strict'
import {events} from '../src/stream.ts'
test('split JSON frames and UTF-8 bytes across arbitrary chunks',async()=>{
  const bytes=new TextEncoder().encode('event: stage\r\ndata: {"message":"预算"}\r\n\r\nevent: result\ndata: {"ok":true}\n\n')
  for(const size of [1,2,7,19,100]){
    const body=new ReadableStream({start(controller){
      for(let i=0;i<bytes.length;i+=size)controller.enqueue(bytes.slice(i,i+size))
      controller.close()
    }})
    assert.deepEqual(await Array.fromAsync(events(new Response(body))),[
      {event:'stage',data:{message:'预算'}},{event:'result',data:{ok:true}}])
  }
})
test('partial final frames fail visibly',async()=>{
  await assert.rejects(()=>Array.fromAsync(events(new Response('event: stage\ndata: {'))),/不完整/)
})
