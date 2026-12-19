/** Split SSE frames at event boundaries, including across partial UTF-8 chunks. */
export async function* events(response:Response){
  if(!response.body) throw new Error('响应流为空')
  const reader=response.body.pipeThrough(new TextDecoderStream()).getReader()
  let pending=''
  try{
    while(true){
      const {done,value}=await reader.read()
      if(done)break
      pending+=value
      const frames=pending.split(/\r?\n\r?\n/)
      pending=frames.pop()!
      for(const frame of frames){
        const lines=frame.split(/\r?\n/)
        const event=lines.find(line=>line.startsWith('event:'))?.slice(6).trim()
        const data=lines.filter(line=>line.startsWith('data:')).map(line=>line.slice(5)).join('\n')
        if(event && data)yield {event,data:JSON.parse(data)}
      }
    }
    if(pending.trim()) throw new Error('行程数据接收不完整，请重试')
  }finally{reader.releaseLock()}
}
