"""Interactive, masked case networks. Only the visible subgraph leaves the server."""
import json
from collections import Counter
from lab import money

PAGE=24

def snapshot(db,network,offset):
    cases=db.execute("""SELECT c.id,c.city,c.priority,c.topic,c.status,c.loss FROM clusters s
        JOIN cases c ON c.id=s.id WHERE s.network=? ORDER BY s.id LIMIT ? OFFSET ?""",
        (network,PAGE,offset)).fetchall()
    nodes=[]
    links=[]
    tags={}
    counts=Counter()
    bycase=[]
    for i,city,priority,topic,status,loss in cases:
        nodes.append([f'C{i:03}',priority,f'{city} · {topic} · {priority} priority · {status} · {money(loss)}'])
        ids=[]
        for gid,kind,hits in db.execute("""SELECT gid,kind,hits FROM edges JOIN tags USING(gid)
                WHERE id=? ORDER BY hits DESC,gid""",(i,)):
            tags[gid]=[f'{kind} {gid}',kind,f'{hits:,} matching complaints across the batch']
            ids.append(gid)
            counts[gid]+=1
        bycase.append(ids)
    # Include at least one masked link for each case, favour links shared on this page.
    order=sorted(tags,key=lambda g:(-counts[g],g))
    rank={g:i for i,g in enumerate(order)}
    keep={min(ids,key=rank.get) for ids in bycase if ids}
    for g in order:
        if len(keep)>=PAGE:break
        keep.add(g)
    index={}
    for g in order:
        if g in keep:
            index[g]=len(nodes)
            nodes.append(tags[g])
    for i,ids in enumerate(bycase):
        links.extend([i,index[g]] for g in ids if g in keep)
    return dict(nodes=nodes,edges=links,cases=len(cases),omitted=len(tags)-len(keep))

def render(data):
    payload=json.dumps(data,ensure_ascii=True).replace('<',r'\u003c').replace('>',r'\u003e').replace('&',r'\u0026')
    return HTML.replace('__DATA__',payload)

def explorer(batch):
    import streamlit as st
    from advanced import networks,ranking
    from lab_ui import window
    networks(batch)
    rows=ranking(batch.db)
    if not rows:
        st.info('No shared identifiers found. Try Similar messages to compare wording.')
        return
    offset=window(f'{len(rows):,} groups · 25 per page',len(rows),25,'3d_groups')
    opts={f'N{i}':(i,n,c,v) for i,n,c,v in rows[offset:offset+25]}
    group=st.selectbox('Explore a connected group',list(opts),format_func=lambda k:
        f'{k}  ·  {opts[k][1]:,} cases  ·  {opts[k][2]:,} mapped cities  ·  {money(opts[k][3])} reported loss')
    gid,count,_,_=opts[group]
    pos=window(f'Group members · {PAGE} per page',count,PAGE,'3d_members_'+group)
    data=snapshot(batch.db,gid,pos)
    st.iframe(render(data),height=510)
    st.caption(f'Cases {pos+1:,}–{pos+data["cases"]:,} of {count:,} · {len(data["edges"])} visible links. Lines connect cases to shared identifiers. Distance has no geographic or risk meaning.')
    if count>PAGE or data['omitted']:
        st.caption(f'This view covers one page and up to {PAGE} identifiers. {data["omitted"]} additional identifiers on this page are hidden. Use Connected groups to inspect all links for a case.')
    with st.expander('View connections as a table'):
        st.dataframe([{'Case':data['nodes'][i][0],'Masked identifier':data['nodes'][j][0],
                       'Priority':data['nodes'][i][1]} for i,j in data['edges']],hide_index=True,width='stretch')

HTML=r"""<!DOCTYPE html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<style>
*{box-sizing:border-box}body{margin:0;color:#e4f1ff;font:13px system-ui;background:#071324;border:1px solid #223b54;border-radius:16px;overflow:hidden}
header,footer,nav{display:flex;align-items:center;gap:7px}header{padding:12px 14px;justify-content:space-between}
strong{color:#77e7d4;font-size:11px;letter-spacing:1.7px}button{background:#13283d;border:1px solid #35516a;color:#daedff;padding:6px 10px;border-radius:8px;font:inherit;cursor:pointer}
button:hover,button:focus-visible,button[aria-pressed=true]{border-color:#5de3ce;color:#80ffe3}
canvas{width:100%;height:330px;display:block;touch-action:none;cursor:grab;background:radial-gradient(ellipse at center,#102c44,transparent 72%),radial-gradient(#1d344b 1px,transparent 1px) center/22px 22px}
canvas:active{cursor:grabbing}footer{gap:16px;flex-wrap:wrap;padding:8px 14px;color:#b3c7dd;font-size:12px}
#readout{margin:0 12px 12px;padding:10px 12px;background:#10253a;border-radius:10px;min-height:60px}
#detail{display:block;color:#b8cde1;font-size:12px;margin-top:4px}
@media(max-width:480px){header{padding:8px}strong{font-size:10px;letter-spacing:0}nav{gap:4px}button{padding:6px}canvas{height:300px}footer{gap:7px;font-size:11px}}
</style>
<header><strong>LINK EXPLORER</strong><nav><button id="spin" aria-pressed="false">Rotate</button><button id="out" aria-label="Zoom out">−</button><button id="plus" aria-label="Zoom in">+</button><button id="reset">Reset</button></nav></header>
<canvas tabindex="0" aria-label="3D network. Drag or use arrow keys to rotate. Press Tab to leave, or space to cycle through nodes."></canvas>
<footer><span style="color:#6ae7d4">◆ Shared ID</span><span style="color:#a9bdff">● Case</span><span style="color:#ff978c">● High priority</span></footer>
<div id="readout" aria-live="polite"><b id="name"></b><span id="detail"></span></div>
<script>
const graph=__DATA__, el=id=>document.getElementById(id), canvas=document.querySelector('canvas'),ctx=canvas.getContext('2d');
const N=graph.nodes.length, E=graph.edges, P=graph.nodes.map(([label,type,info],i)=>{
 const z=1-2*(i+.5)/N,r=Math.sqrt(1-z*z),a=i*2.39996;
 return {i,label,type,info,p:[r*Math.cos(a),r*Math.sin(a),z],near:new Set(),hub:i>=graph.cases};
});
for(const [a,b] of E){P[a].near.add(b);P[b].near.add(a)}
// Bounded 3D spring layout. No edge is inferred from visual proximity.
for(let t=0;t<140;t++){
 const force=P.map(v=>v.p.map(x=>-.08*x));
 for(let i=0;i<N;i++)for(let j=i+1;j<N;j++){
  const d=P[i].p.map((x,k)=>x-P[j].p[k]),l=Math.hypot(...d)+.001;
  const f=.33/(l*l*l)-(P[i].near.has(j)?.65*(l-1)/l:0);
  for(let k=0;k<3;k++){force[i][k]+=f*d[k];force[j][k]-=f*d[k]}
 }
 for(const v of P){const f=force[v.i],step=Math.min(.14,(.1*(1-t/140)+.002)/(Math.hypot(...f)+.001));v.p=v.p.map((x,k)=>x+step*f[k])}
}
let radius=Math.max(...P.map(v=>Math.hypot(...v.p)));
// Start with the longest span horizontal to keep small chains readable.
let span=0,axis=[1,0,0];
for(const a of P)for(const b of P){
 const delta=a.p.map((x,k)=>x-b.p[k]),len=Math.hypot(...delta);
 if(len>span){span=len;axis=delta.map(x=>x/len)}
}
const cross=(a,b)=>[a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]];
const dot=(a,b)=>a.reduce((s,x,k)=>s+x*b[k],0);
let up=cross(axis,Math.abs(axis[2])<.9?[0,0,1]:[0,1,0]);
up=up.map(x=>x/Math.hypot(...up));
let depth=cross(axis,up);
for(const v of P)v.p=[dot(v.p,axis),dot(v.p,up),dot(v.p,depth)];
let yaw=.28,pitch=-.18,zoom=1,focus=-1,hover=-1,drag=null,run=false,width,height,last=0;
const clamp=(x,a,b)=>Math.min(b,Math.max(a,x));
function select(i){
 focus=i;const v=P[i];
 el('name').textContent=v?v.label+'  ·  '+v.near.size+' visible connections':'Drag to rotate · Select a node to trace its links';
 el('detail').textContent=v?v.info:'Use + and − to zoom. Select empty space to clear.';
 draw();
}
function draw(){
 const s=Math.sin(yaw),c=Math.cos(yaw),u=Math.sin(pitch),w=Math.cos(pitch);
 const size=Math.min(width*.36,height*.41)*zoom/radius;
 for(const v of P){
  const [x,y,z]=v.p,h=z*c-x*s;
  v.z=(h*w+y*u)/radius;v.scale=1/(1-.2*v.z);
  v.x=width/2+(x*c+z*s)*Math.min(width*.36,height*.74)*zoom/radius*v.scale;v.y=height/2+(y*w-h*u)*size*v.scale;
  v.r=(v.hub?11:8)*(N>24?.78:1)*v.scale;
  v.color=v.hub?'#6ae7d4':v.type==='High'?'#ff978c':'#a9bdff';
 }
 ctx.clearRect(0,0,width,height);
 for(const [a,b] of E){
  const v=P[a],q=P[b],hot=focus===a||focus===b;
  ctx.globalAlpha=hot?1:focus>=0?.09:.56;ctx.strokeStyle=hot?'#86ffe7':'#669abb';ctx.lineWidth=hot?2.6:1.4;
  ctx.beginPath();ctx.moveTo(v.x,v.y);ctx.lineTo(q.x,q.y);ctx.stroke();
 }
 for(const v of [...P].sort((a,b)=>a.z-b.z)){
  const hot=v.i===focus||hover===v.i,lit=focus<0||hot||v.near.has(focus);
  ctx.globalAlpha=lit?1:.2;ctx.save();ctx.translate(v.x,v.y);
  if(hot){ctx.beginPath();ctx.arc(0,0,v.r+6,0,7);ctx.strokeStyle='white';ctx.lineWidth=1.6;ctx.stroke()}
  ctx.save();if(v.hub)ctx.rotate(Math.PI/4);
  ctx.shadowColor=v.color;ctx.shadowBlur=hot?18:9;ctx.fillStyle=v.color;ctx.beginPath();
  if(v.hub)ctx.rect(-.76*v.r,-.76*v.r,1.52*v.r,1.52*v.r);else ctx.arc(0,0,v.r,0,7);
  ctx.fill();ctx.restore();
  if(lit&&(N<=14||hot||focus>=0||v.hub&&N<=28)){
   ctx.font='600 12px system-ui';ctx.textAlign='center';ctx.lineWidth=4;ctx.strokeStyle='#09192a';ctx.fillStyle='#f0f7ff';
   ctx.strokeText(v.label,0,v.r+17);ctx.fillText(v.label,0,v.r+17)
  }
  ctx.restore()
 }
 ctx.globalAlpha=1;
}
function hit(e){return [...P].sort((a,b)=>b.z-a.z).find(v=>Math.hypot(v.x-e.offsetX,v.y-e.offsetY)<v.r+7)?.i??-1}
function animate(t){if(!run)return;yaw+=Math.min(50,t-last)*.00026;last=t;draw();requestAnimationFrame(animate)}
function rotate(on){if(run===on)return;run=on;el('spin').setAttribute('aria-pressed',String(on));el('spin').textContent=on?'Pause':'Rotate';if(on){last=performance.now();requestAnimationFrame(animate)}}
canvas.onpointerdown=e=>{rotate(false);canvas.setPointerCapture(e.pointerId);drag=[e.clientX,e.clientY,yaw,pitch]};
canvas.onpointermove=e=>{if(drag){yaw=drag[2]+(e.clientX-drag[0])*.011;pitch=drag[3]-(e.clientY-drag[1])*.011}else{hover=hit(e);canvas.style.cursor=hover>=0?'pointer':'grab'}draw()};
canvas.onpointerup=e=>{if(drag&&Math.hypot(e.clientX-drag[0],e.clientY-drag[1])<6)select(hit(e));drag=null};
canvas.onpointercancel=()=>drag=null;canvas.onpointerleave=()=>{hover=-1;draw()};
canvas.onkeydown=e=>{if(!['ArrowLeft','ArrowRight','ArrowDown','ArrowUp',' ','Escape'].includes(e.key))return;e.preventDefault();rotate(false);
 if(e.key===' ')select((focus+1)%N);if(e.key==='Escape')select(-1);
 yaw+=.18*((e.key==='ArrowRight')-(e.key==='ArrowLeft'));pitch+=.18*((e.key==='ArrowUp')-(e.key==='ArrowDown'));draw()};
el('spin').onclick=()=>rotate(!run);
el('plus').onclick=()=>{zoom=clamp(zoom*1.2,.55,3);draw()};
el('out').onclick=()=>{zoom=clamp(zoom/1.2,.55,3);draw()};
el('reset').onclick=()=>{rotate(false);yaw=.28;pitch=-.18;zoom=1;hover=-1;select(-1)};
new ResizeObserver(()=>{width=canvas.clientWidth;height=canvas.clientHeight;const d=Math.min(devicePixelRatio||1,2);canvas.width=width*d;canvas.height=height*d;ctx.setTransform(d,0,0,d,0,0);select(focus)}).observe(canvas);
</script></html>"""
