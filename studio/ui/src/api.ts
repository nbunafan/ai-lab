import {events} from './stream'
import type {Journey,Settings} from './types'

export class RequestError extends Error {
  status:number
  constructor(message:string,status:number){super(message);this.status=status}
}
async function request(path:string,data?:unknown){
  const response=await fetch('/api/'+path,data===undefined?{}:{
    method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(data)
  })
  if(!response.ok){
    const info=await response.json().catch(()=>({}))
    const message=typeof info.detail==='string'?info.detail:'请检查输入内容和数值范围。'
    throw new RequestError(message,response.status)
  }
  return response
}

export async function api<T>(path:string,data?:unknown):Promise<T>{
  return (await request(path,data)).json()
}

export async function plan(text:string,settings:Settings,parent:string|null,
                           onStep:(line:string)=>void):Promise<Journey>{
  const r=await request('journeys',{text,settings,parent})
  let journey:Journey|undefined
  for await(const {event,data} of events(r)){
    if(event==='stage')onStep(data.message)
    if(event==='failure')throw new Error(data.message)
    if(event==='result')journey=data as Journey
  }
  if(!journey)throw new Error('行程尚未完成，请重试。')
  return journey
}

export function download(name:string,data:unknown){
  const a=document.createElement('a')
  a.href=URL.createObjectURL(new Blob([JSON.stringify(data,null,2)],{type:'application/json'}))
  a.download=name+'.json';a.click()
  setTimeout(()=>URL.revokeObjectURL(a.href),1200)
}
export const percent=(x:number)=>(x*100).toFixed(1)+'%'
export const when=(s:string)=>new Date(s).toLocaleString('zh-CN',{month:'numeric',day:'numeric',hour:'2-digit',minute:'2-digit'})
export const clock=(m:number)=>String(Math.floor(m/60)).padStart(2,'0')+':'+String(m%60).padStart(2,'0')
