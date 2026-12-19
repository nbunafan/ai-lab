<script setup>
import { ref, computed, onErrorCaptured, watch } from 'vue'
import { getIndoorBuildingModel } from './data/indoorModels'
import IndoorNavigator3D from './components/route/IndoorNavigator3D.vue'
import { shortestRoute } from './routing.mjs'

const b = getIndoorBuildingModel(1)
const nodes = b.floors.flatMap(f => f.nodes)
const stops = nodes.filter(n => ['ENTRANCE','ROOM'].includes(n.type))
const start = ref(10001), end = ref(10030), mode = ref('any'), active = ref(1)
const webgl = !!document.createElement('canvas').getContext('webgl2')
const use3D = ref(webgl)
const viewError = ref(false)
onErrorCaptured(() => { viewError.value = true; use3D.value = false; return false })
const result = computed(() => shortestRoute(b, start.value, end.value, mode.value))
const focus = computed(() => b.floors.find(f => f.id === active.value))
const onFloor = (n) => n.floorId === active.value
const find = (id) => nodes.find(n => n.id === id)
const included = (id) => result.value?.path.some(n => n.id === id)
const usedEdge = (id) => result.value?.legs.some(n => n.id === id)
const plan = computed(() => result.value && ({
  id: 'sample', path: result.value.path, steps: result.value.path.map((node,i) => ({
    id: String(node.id), title: node.label, floorName: node.floorName,
    description: i === result.value.path.length - 1 ? '到达目的地' : '下一站为 ' + result.value.path[i+1].label
  }))
}))
function swap(){ [start.value,end.value] = [end.value,start.value] }
watch(start, () => { active.value = find(start.value).floorId })
</script>

<template>
<main>
  <div class="heading">
    <div><div class="kicker">CAMPUS ROUTES　/　04 FLOORS</div><h1>图书馆室内导航</h1></div>
    <button v-if="webgl && !viewError" @click="use3D=!use3D">{{use3D?'查看平面图':'查看三维视图'}}</button>
  </div>
  <p class="muted">课程模型 · 34 个节点、42 条双向边。按模拟通行时间选择路径，点击下方途经点可切换楼层。</p>
  <section class="controls">
    <label>出发点<select v-model="start"><option v-for="n in stops" :value="n.id" :key="n.id">{{n.label}}</option></select></label>
    <button aria-label="交换起终点" @click="swap">⇄</button>
    <label>目的地<select v-model="end"><option v-for="n in stops" :value="n.id" :key="n.id">{{n.label}}</option></select></label>
    <label>换层方式<select v-model="mode"><option value="any">不限</option><option value="elevator">只坐电梯</option><option value="stairs">只走楼梯</option></select></label>
  </section>
  <template v-if="result">
    <div class="steps">
      <b>{{result.seconds}} 秒 · {{result.meters.toFixed(1)}} 米</b>
      <button v-for="n in result.path" :key="n.id" :class="{selected:onFloor(n)}" @click="active=n.floorId">{{n.label}}</button>
    </div>
    <IndoorNavigator3D v-if="use3D" :plan="plan" :active-floor-id="active" :building-id="1"
                       @change-floor="value=>active=Number(value)" />
    <section v-else class="flat">
      <div class="steps"><strong>楼层平面图</strong>
        <button v-for="floor in b.floors" :key="floor.id" :class="{selected:floor.id===active}" @click="active=floor.id">{{floor.name}}</button>
      </div>
      <svg viewBox="-6 -9 32 23" role="img" :aria-label="focus.name+' 线路'">
        <rect v-for="s in focus.spaces" :key="s.id" :x="s.x-s.width/2" :y="s.y-s.depth/2" :width="s.width" :height="s.depth" rx=".42" :fill="s.kind==='corridor'?'#1d3230':'#2c4342'" />
        <line v-for="e in focus.edges" :key="e.id" :x1="find(e.fromNodeId).x" :y1="find(e.fromNodeId).y" :x2="find(e.toNodeId).x" :y2="find(e.toNodeId).y" :stroke="usedEdge(e.id)?'#abe9c4':'#587c78'" :stroke-width="usedEdge(e.id)?.25:.09" />
        <g v-for="n in focus.nodes" :key="n.id">
          <circle :cx="n.x" :cy="n.y" :r="included(n.id)?.36:.2" :fill="included(n.id)?'#ffb666':'#82a4a1'"/>
          <text v-if="n.type!=='CORNER'" :x="n.x" :y="n.y-.7" text-anchor="middle" font-size=".66" fill="#f6fbf5">{{n.label.slice(3)}}</text>
        </g>
      </svg>
    </section>
  </template>
  <p v-else>当前通行条件下没有连通路径。</p>
</main>
</template>
<style>
*{box-sizing:border-box}body{background:#101b1b;color:#eaf6f1;font:15px 'Segoe UI','Microsoft YaHei',sans-serif}
main{max-width:1150px;margin:auto;padding:34px 24px 64px}h1,h2,p{margin:0}h1{font-size:30px;margin:8px 0}.kicker{font-size:12px;color:#9cdac2;letter-spacing:2px;font-weight:700}.muted,label{color:#adc0bf;line-height:1.7}
.heading,.controls,.steps{display:flex;gap:12px;align-items:center;flex-wrap:wrap}.heading{justify-content:space-between}
.controls{margin:22px 0 15px;align-items:flex-end}.controls label{flex:1;min-width:164px;font-size:13px}
select,button{background:#203431;color:#eaf6f1;border:1px solid #3c5550;border-radius:8px;font:inherit;cursor:pointer}
select{width:100%;display:block;margin-top:4px;height:43px;padding:0 10px;font-size:15px}
button{padding:9px 13px}.controls button{height:43px;font-size:19px}.steps{gap:8px;margin-bottom:18px}.steps b{color:#ffd39b;margin-right:6px}
.steps button{font-size:13px}.selected{background:#afeac8;color:#17352d;border-color:#afeac8}
.flat{border-radius:18px;background:#152523;padding:22px}.flat svg{display:block;width:100%;max-height:510px}
:focus-visible{outline:2px solid #ffe5bf;outline-offset:3px}button:hover{border-color:#b3ead0}
@media(max-width:580px){main{padding:20px 13px}.controls label{min-width:100%}.controls button{height:32px;padding:2px 14px}.flat{padding:10px}h1{font-size:24px}}
</style>
