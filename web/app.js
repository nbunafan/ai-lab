"use strict";
const $ = id => document.getElementById(id);
const names = ["生气","厌恶","恐惧","高兴","中性","悲伤","惊讶"];
const total = values => values.reduce((x,y)=>x+y,0);
const signed = n => (n>0?"+":"")+n;
const pct = n => (n*100).toFixed(2)+"%";
const fmt = n => n.toLocaleString("en-US");
const archive = $("snapshots") ? JSON.parse($("snapshots").textContent) : null;
const storageKey = "reviewlab-mesh-1";
let info, active, ratio=false, version=0, ticket=0, reviews=[], edited=false, pending=false;
function report(message=""){
  $("notice").textContent=message;
  $("notice").hidden=!message;
  if(message)$("notice").scrollIntoView({block:"nearest"});
}
function readLocal(){
  try{const data=JSON.parse(localStorage.getItem(storageKey)||"[]");return Array.isArray(data)?data:[];}
  catch{return [];}
}
async function query(url,options){
  const r=await fetch(url,options);
  if(!r.ok){const e=new Error("HTTP "+r.status);e.status=r.status;throw e;}
  return r.json();
}
function stat(title,main,sub,cls=""){
  const card=document.createElement("div");card.className="stat";
  for(const [tag,content,kind] of [["span",title,"key"],["strong",main,cls],["small",sub,""]]){
    const item=document.createElement(tag);item.className=kind;item.textContent=content;card.append(item);
  }
  return card;
}
function updateCards(d){
  const signClass=n=>n>=0?"gain":"loss";
  $("summary").replaceChildren(
    stat("候选准确率",pct(d.after.accuracy),"基准 "+pct(d.before.accuracy)+"　"+signed(d.pp.toFixed(2))+" 个百分点",signClass(d.pp)),
    stat("宏平均 F1",pct(d.after.macro_f1),"基准 "+pct(d.before.macro_f1)+"　"+signed(d.f1_pp.toFixed(2))+" 个百分点",signClass(d.f1_pp)),
    stat("纠正 / 新增错误",fmt(d.corrected)+" / "+fmt(d.regressed),"两种判断方向相反的样本"),
    stat("净增正确样本",signed(d.net),fmt(d.before.correct)+" → "+fmt(d.after.correct)+" 个正确预测",signClass(d.net)));
}
function drawMatrix(){
  const matrix=$("matrix"), cm=active.after.matrix;
  matrix.replaceChildren();
  const head=matrix.createTHead().insertRow();
  ["真 / 预测",...names].forEach(label=>{
    const th=document.createElement("th");th.scope="col";th.textContent=label;head.append(th);
  });
  const body=matrix.createTBody();
  cm.forEach((row,i)=>{
    const tr=body.insertRow(), th=document.createElement("th");th.scope="row";th.textContent=names[i];tr.append(th);
    const count=total(row);
    row.forEach((v,j)=>{
      const hit=i===j, share=v/Math.max(1,count), interactive=!hit && v>0;
      const el=document.createElement(interactive?"button":"span");
      el.textContent=ratio?(100*share).toFixed(1)+"%":String(v);
      el.title=names[i]+" → "+names[j]+"，"+v+" 个，占该行 "+pct(share);
      el.setAttribute("aria-label",el.title);
      if(hit){
        el.style.backgroundColor="rgba(9,113,97,"+(0.2+0.8*share)+")";el.style.color=share>0.43?"white":"#103b35";
      }else{
        el.style.backgroundColor=v?"rgba(241,127,71,"+Math.min(.75,.025+share*2.8)+")":"#f1f4f5";
        el.style.color=v?"#71391e":"#71838b";
      }
      if(interactive){
        el.dataset.group=i+","+j;
        el.setAttribute("aria-pressed",el.dataset.group===$("pair").value);
        el.addEventListener("click",()=>{
          if(pending||!canLeave())return;
          $("pair").value=el.dataset.group;showGroup();
          if(innerWidth<950) $("pair").scrollIntoView({behavior:"smooth",block:"center"});
        });
      }
      tr.insertCell().append(el);
    });
  });
}
function drawBars(d){
  const values=names.map((_,i)=>total(d.fixed[i])-total(d.lost[i]));
  const bound=Math.max(1,...values.map(Math.abs));
  $("bars").replaceChildren();
  values.forEach((v,i)=>{
    const row=document.createElement("div"),track=document.createElement("div"),bar=document.createElement("i"),n=document.createElement("b");
    row.className="bar";track.className="track";bar.style.width=(50*Math.abs(v)/bound)+"%";
    n.textContent=signed(v);n.className=v<0?"neg":"pos";if(v<0)bar.className="down";
    row.title="纠正 "+total(d.fixed[i])+" 个，新增错误 "+total(d.lost[i])+" 个";
    track.append(bar);row.append(names[i],track,n);$("bars").append(row);
  });
  const hi=Math.max(...values),lo=Math.min(...values);
  const parts=[];
  if(hi>0)parts.push("「"+names[values.indexOf(hi)]+"」净多判对 "+hi+" 个");
  if(lo<0)parts.push("「"+names[values.indexOf(lo)]+"」净少判对 "+Math.abs(lo)+" 个");
  $("takeaway").textContent=parts.length?parts.join("，")+"。":"七个类别的正确预测数均未改变。";
}
function key(r){return [r.model,r.actual,r.predicted].join(":");}
function current(){const [actual,predicted]=$("pair").value.split(",").map(Number);return {model:active.candidate,actual,predicted};}
function getCurrentRecord(){return reviews.find(r=>key(r)===key(current()));}
let selectedPair="";
function showGroup(){
  selectedPair=$("pair").value;
  const {actual:i,predicted:j}=current(), row=active.after.matrix[i],count=row[j];
  const r=getCurrentRecord();version=r?.version||0;
  $("state").value=r?.state||"todo";$("note").value=r?.note||"";
  $("detail").textContent=count+" 个，占真实「"+names[i]+"」的 "+pct(count/total(row))+"，其中 "+active.lost[i][j]+" 个原本判对。";
  $("result").textContent=r?"已保存第 "+version+" 版":"";
  $("matrix").querySelectorAll("button").forEach(btn=>btn.setAttribute("aria-pressed",btn.dataset.group===selectedPair));
  edited=false;
}
function canLeave(){return !edited || window.confirm("当前笔记尚未保存。放弃本次修改并切换？");}
function lock(value){
  pending=value;
  for(const id of ["base","candidate","swap","pair","state","note","save","export","raw","ratio"])$(id).disabled=value;
}
function align(){
  for(const [id,other] of [["base","candidate"],["candidate","base"]])
    Array.from($(id).options).forEach(opt=>opt.disabled=opt.value===$(other).value);
}
async function change(){
  const base=$("base").value, candidate=$("candidate").value, requestId=++ticket;
  lock(true);report();
  try{
    const d=archive?archive.comparisons[base+":"+candidate]:await query("/api/compare?base="+encodeURIComponent(base)+"&candidate="+encodeURIComponent(candidate));
    if(requestId!==ticket)return;
    active=d;align();updateCards(d);drawBars(d);
    const groups=[];
    d.after.matrix.forEach((row,i)=>row.forEach((v,j)=>{if(i!==j&&v)groups.push([i,j,v]);}));
    groups.sort((a,b)=>b[2]-a[2]);
    $("pair").replaceChildren(...groups.map(([i,j,v])=>new Option(names[i]+" → "+names[j]+"　"+v+" 个",i+","+j)));
    drawMatrix();showGroup();
  }catch(e){
    if(active){$("base").value=active.base;$("candidate").value=active.candidate;align();}
    report("读取对比失败，请检查本地服务后重试。");
  }finally{if(requestId===ticket)lock(!active);}
}
async function save(){
  lock(true);report();
  const row={...current(),state:$("state").value,note:$("note").value.trim(),version};
  try{
    let saved;
    if(archive){
      reviews=readLocal();
      if((getCurrentRecord()?.version||0)!==version)throw Object.assign(new Error(),{status:409});
      saved={...row,version:version+1};
      localStorage.setItem(storageKey,JSON.stringify([...reviews.filter(r=>key(r)!==key(row)),saved]));
    }else saved=await query("/api/reviews",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(row)});
    reviews=[...reviews.filter(r=>key(r)!==key(row)),saved];showGroup();
    $("result").textContent="已保存第 "+saved.version+" 版 · "+names[row.actual]+" → "+names[row.predicted];
  }catch(e){
    if(e.status===409){
      const draft=$("note").value;
      try{reviews=archive?readLocal():await query("/api/reviews");showGroup();}
      catch{report("记录已在另一页更新。请先复制笔记，再刷新页面。");return;}
      $("result").textContent="已读入其他页面保存的版本。本次未保存的笔记为「"+draft+"」。";
    }else report("保存失败，请检查本地存储权限或服务状态。");
  }finally{lock(false);}
}
function downloadReport(){
  const data={dataset:info,comparison:active,reviews:reviews.filter(x=>x.model===active.candidate)};
  const url=URL.createObjectURL(new Blob([JSON.stringify(data,null,2)],{type:"application/json"}));
  const a=document.createElement("a");a.href=url;a.download="review-"+active.base+"-"+active.candidate+".json";a.click();
  setTimeout(()=>URL.revokeObjectURL(url),1000);
}
async function start(){
  lock(true);
  try{
    [info,reviews]=archive?[archive.info,readLocal()]:await Promise.all([query("/api/info"),query("/api/reviews")]);
    $("coverage").textContent=fmt(info.valid)+" 个有效样本 / "+fmt(info.valid+info.failed)+" 张测试图像　关键点提取率 "+pct(info.valid/(info.valid+info.failed));
    $("footerCount").textContent=Object.keys(info.models).length+" 个模型 · 配对比较";
    $("storeMode").textContent=archive?"离线版 · 笔记保存在当前浏览器":"本地服务 · 笔记保存在 SQLite";
    for(const id of ["base","candidate"]){
      for(const [k,v] of Object.entries(info.models))$(id).append(new Option(v,k));
      $(id).addEventListener("change",()=>{if(!canLeave()){$(id).value=active[id];return;}change();});
    }
    $("base").value="lgb";$("candidate").value="vote";
    $("swap").onclick=()=>{if(!canLeave())return;[$("base").value,$("candidate").value]=[$("candidate").value,$("base").value];change();};
    for(const id of ["raw","ratio"])$(id).onclick=()=>{
      ratio=id==="ratio";$("ratio").setAttribute("aria-pressed",ratio);$("raw").setAttribute("aria-pressed",!ratio);drawMatrix();
    };
    $("pair").onchange=()=>{if(!canLeave()){$("pair").value=selectedPair;return;}showGroup();};
    $("state").onchange=$("note").oninput=()=>{edited=true;$("result").textContent="有尚未保存的修改";};
    $("save").onclick=save;$("export").onclick=downloadReport;
    await change();
  }catch{report("数据加载失败。请启动本地服务，或直接打开独立的 demo.html。");}
}
$("about").onclick=()=>$("help").showModal();
$("close").onclick=()=>$("help").close();
start();
