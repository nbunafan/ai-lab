export interface Site {
  id:string;name:string;x:number;y:number;opens:number;closes:number;visit:number;
  price:number;indoor:boolean;themes:string[];detail:string
}
export interface Card {id:string;group:string;team:string;title:string;answer:string;manual:boolean}
export interface Config {
  sites:Site[];gate:Site;teams:Record<string,string>;cards:Card[];version:string;dense:boolean;llm:boolean;
  thresholds:{semantic:number;lexical:number;gap:number}
}
export interface Settings {
  start:string;minutes:number;budget:number;pace:string;indoor:boolean;
  required:string[];excluded:string[];theme?:string
}
export interface Stop {
  id:string;name:string;arrival:string;entry:string;leave:string;walk:number;wait:number;price:number;
  minutes:number;indoor:boolean;detail:string
}
export interface Journey {
  id:string;created:string;parent:string|null;query:string;settings:Settings;engine:string;retrieval:string;
  intent:{theme:string;tags:string[];llm:{theme:string;pace:string}|null;changes:string[]};
  candidates:{name:string;id:string;similarity:number|null;weight:number;match:boolean}[];
  plan: {ok:false;reason:string;states:number} | {ok:true;states:number;stops:Stop[];total:number;
    walk:number;wait:number;meters:number;price:number;end:string;return_walk:number;score:number}
}
export interface Ticket {
  id:string;created:string;text:string;group:string;team:string;state:'pending'|'confirmed'|'escalated';version:number;
  method:string;classifier:number;gap:number;reasons:string[];sensitive:boolean;
  top:{id:string;title:string;lexical:number;semantic:number|null;fusion:number}[];
  suggestion:{text:string;source:string;version:string}|null;
  decision:{group:string;source:string|null;note:string;action:string}|null
}
export interface Scores {
  known:number;unknown:number;top1:number;top3:number;lexical_top1:number;dense_top1:number;
  team_correct:number;team_macro_f1:number;drafts:number;drafts_correct:number;unknown_held:number;coverage:number
}
export interface Metrics {train:number;validation:number;test:number;hybrid:Scores;lexical:Scores;
  travel:{n:number;qwen:number;joint:number;rules:number}}
