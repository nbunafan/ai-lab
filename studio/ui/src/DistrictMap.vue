<script setup lang="ts">
import {computed} from 'vue'
import type {Site,Journey,Settings} from './types'
const props=defineProps<{sites:Site[];gate:Site;trip?:Journey;focus:string;settings:Settings}>()
const emit=defineEmits<{focus:[value:string]}>()
const path=computed(()=>props.trip?.plan.ok ? props.trip.plan.stops.map(s=>s.id):[])
const lookup=computed(()=>Object.fromEntries(props.sites.map(x=>[x.id,x])))
const points=computed(()=>[props.gate,...path.value.map(k=>lookup.value[k]),props.gate].map(s=>s.x+','+s.y).join(' '))
const blocks=[
  [2,3,25,20],[30,3,27,20],[62,3,34,12],[62,18,24,11],[100,4,22,14],[129,2,13,26],[146,3,27,17],
  [3,27,13,26],[19,27,16,23],[39,27,17,17],[61,33,23,10],[89,32,16,12],[109,23,14,18],[128,33,17,15],[150,26,23,19],
  [4,58,25,17],[33,54,17,11],[53,50,19,15],[77,48,20,9],[103,47,19,13],[127,53,11,16],[147,50,26,13],
  [2,82,14,22],[20,82,19,21],[45,80,18,21],[68,88,29,19],[102,90,15,14],[123,90,20,15],[150,84,22,20]
]
</script>
<template>
<div class="city">
  <svg viewBox="-3 -2 184 116" aria-label="澄湾片区示意图" role="img">
    <rect x="-3" y="-2" width="184" height="116" fill="#f4f1e6"/>
    <g fill="#e5e2d6" stroke="#e0dfce" stroke-width=".24">
      <rect v-for="(b,i) in blocks" :x="b[0]" :y="b[1]" :width="b[2]" :height="b[3]" rx="1.7" :key="i"/>
    </g>
    <g stroke="#fafaf0" fill="none" stroke-width="1.8">
      <path d="M-8 6L185 62M-8 87L182 29M68 -4L114 122M41 -6L23 118M123 -7L145 120"/>
      <path d="M-5 40L182 102M-5 53H186M-5 25H185M37 2V118M58 0V120M99 0V120M146 0V112"/>
    </g>
    <path fill="#cee0c4" d="M0 60L20 54 35 68 27 79 2 83zM114 85Q130 65 148 74L174 99 155 110 117 106Z"/>
    <path fill="none" stroke="#bcdae0" stroke-width="7" d="M-5 91C26 105 34 59 71 79S114 47 142 75T188 67"/>
    <path fill="#bcdae0" d="M39 87Q33 75 54 72T72 86L54 94Z"/>
    <path fill="none" stroke="#fffef7" stroke-width="2.4" d="M85 64l8 27M119 53l9 22M65 60l-7 25M158 75l8 32"/>
    <g fill="#76a582" opacity=".58">
      <circle v-for="n in 54" :key="n" :cx="n%2?119+n*0.77:2+n*.42" :cy="n%2?92+Math.sin(n*5.3)*7:70+Math.cos(n*3.5)*7" :r=".5+n%4*.25"/>
    </g>
    <text x="73" y="76" font-size="3.2" fill="#548c97" letter-spacing="2" transform="rotate(11,73,76)">澄湾河</text>
    <template v-if="path.length">
      <polyline :points="points" stroke="white" stroke-width="2.5" fill="none" stroke-linejoin="round"/>
      <polyline :points="points" stroke="#127a63" stroke-width="1.22" fill="none" stroke-linejoin="round" stroke-dasharray="2.2 1.1"/>
    </template>
  </svg>
  <button type="button" v-for="site in [...sites,gate]" :key="site.id" class="pin"
          :class="{on:path.includes(site.id),start:site===gate,pointed:focus===site.id,off:settings.excluded.includes(site.id)}"
          :style="{left:(site.x+3)/184*100+'%',top:(site.y+2)/116*100+'%'}"
          @click="emit('focus',site.id)" :aria-label="'查看'+site.name">
    <span>{{site===gate?'始':path.includes(site.id)?path.indexOf(site.id)+1:settings.required.includes(site.id)?'★':'•'}}</span>
    <b>{{site.name}}</b>
  </button>
</div>
</template>
