const $=s=>document.querySelector(s),q=$('#q'),results=$('#results'),matches=$('#matches'),toggle=$('#toggle')
function menu(open){toggle.setAttribute('aria-expanded',open);$('#nav').classList.toggle('open',open)}
toggle.onclick=()=>menu(toggle.getAttribute('aria-expanded')!=='true')
document.addEventListener('click',e=>{
 if(!e.target.closest('#toggle'))menu(false)
 if(!e.target.closest('.finder,.try'))results.hidden=true
})
document.addEventListener('keydown',e=>{
 if(e.key==='Escape'){
 if(!results.hidden){results.hidden=true;q.focus()}
 if(toggle.getAttribute('aria-expanded')==='true'){menu(false);toggle.focus()}
 }
})
$('#close').onclick=()=>{results.hidden=true;q.focus()}
const norm=s=>s.toLowerCase().replace(/['’.,#]/g,'').trim()
let data
async function search(){
 $('#results .more').href='/search?q='+encodeURIComponent(q.value.trim())
 const term=norm(q.value)
 results.hidden=!term
 if(!term)return
 $('#count').textContent='Searching…'
 matches.replaceChildren()
 try{
 data??=fetch('/assets/search.json').then(r=>r.json()).then(rows=>rows.map(([name,id,path,series,detail])=>({name,id,path,series:detail||series,key:norm([name,id,series,detail].join(' '))})))
 const rows=await data
 if(norm(q.value)!==term)return
 const words=term.split(/\s+/),hits=rows.filter(r=>words.every(w=>r.key.includes(w)||norm(r.id)===term.replace(/^56/,'')&&term.length>6))
 hits.sort((a,b)=>Number(norm(b.id)===term||norm(b.name)===term)-Number(norm(a.id)===term||norm(a.name)===term))
 $('#count').textContent=hits.length?(hits.length>50?'First 50 of ':'')+hits.length+(hits.length===1?' match':' matches'):'No matches here. Try the full catalog.'
 for(const r of hits.slice(0,50)){
 const a=document.createElement('a'),s=document.createElement('span')
 a.href=r.path
 const title=document.createElement('span'),sub=document.createElement('small');title.textContent=r.name;sub.textContent=r.series;title.append(sub);a.append(title);s.textContent='#'+r.id;a.append(s);matches.append(a)
 }
 matches.scrollTop=0
 }catch{data=null;$('#count').textContent='Please use the full catalog below.'}
}
q.oninput=search
$('form').onsubmit=e=>{e.preventDefault();search();$('.finder').scrollIntoView({block:'center'})}
document.querySelectorAll('.try button').forEach(b=>b.onclick=()=>{q.value=b.textContent;q.focus();search()})
const snow=$('#snow')
for(let i=0;i<72;i++){
 const f=document.createElement('i'),size=1+Math.random()*3
 f.style.cssText='left:'+Math.random()*100+'%;width:'+size+'px;height:'+size+'px;opacity:'+(size/6)+';animation-duration:'+(12+Math.random()*19)+'s;animation-delay:-'+Math.random()*32+'s'
 $('#flakes').append(f)
}
let paused=false
snow.onclick=()=>{
 paused=!paused
 document.querySelectorAll('#flakes i').forEach(f=>f.style.animationPlayState=paused?'paused':'running')
 snow.setAttribute('aria-label',paused?'Resume snowfall':'Pause snowfall')
 snow.querySelector('path').setAttribute('d',paused?'M7 5v14l11-7z':'M9 6v12m6-12v12')
}
