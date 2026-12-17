(()=>{
const $=s=>document.querySelector(s),nav=$('#nav'),toggle=$('#toggle')
function menu(open){toggle.setAttribute('aria-expanded',open);nav.classList.toggle('open',open)}
toggle.onclick=()=>menu(!nav.classList.contains('open'))
document.addEventListener('click',e=>{if(!toggle.contains(e.target))menu(false)})
document.addEventListener('keydown',e=>{if(e.key==='Escape'&&nav.classList.contains('open')){menu(false);toggle.focus()}})
function failed(img){
 if(img.closest('main')&&!img.hidden){
 img.hidden=true
 const note=document.createElement('span')
 note.className='missing';note.textContent='Photo unavailable'
 img.after(note)
 }}
document.addEventListener('error',e=>{if(e.target instanceof HTMLImageElement)failed(e.target)},true)
document.querySelectorAll('main img').forEach(i=>{if(i.complete&&!i.naturalWidth)failed(i)})
const norm=s=>String(s).toLowerCase().replace(/[’'.,#]/g,'').trim()
function button(text){let b=document.createElement('button');b.type='button';b.textContent=text;return b}
function paginate(list,all,field,size,build){
 let page=0,hits=all
 const pager=document.createElement('div'),back=button('Previous'),next=button('Next'),status=document.createElement('span')
 status.setAttribute('role','status')
 pager.className='paging';pager.append(back,status,next);list.after(pager)
 const message=document.createElement('p')
 message.className='count';message.setAttribute('role','status')
 list.before(message)
 const render=(reset=false)=>{
 const max=Math.ceil(hits.length/size)
 list.replaceChildren(...hits.slice(size*page,size*(page+1)).map(build))
 pager.hidden=max<=1
 status.textContent=(page+1)+' / '+max
 back.disabled=!page;next.disabled=page+1>=max
 message.textContent=hits.length?('Showing '+(page*size+1)+'–'+Math.min(size*(page+1),hits.length)+' of '+hits.length.toLocaleString()):'No matches. Try a shorter name or an item number.'
 if(reset){message.tabIndex=-1;message.focus({preventScroll:true});message.scrollIntoView({block:'start'})}
 }
 next.onclick=()=>{page++;render(true)}
 back.onclick=()=>{page--;render(true)}
 function apply(){
 const term=norm(field.value),words=term.split(/\s+/)
 page=0;hits=term?all.filter(x=>words.every(w=>x.key.includes(w))):all
 if(term&&list.id==='found')hits.sort((a,b)=>Number(b.id===term)-Number(a.id===term))
 if(!term&&list.id==='found'){message.textContent='';list.replaceChildren();pager.hidden=true;return}
 render()
 }
 field.addEventListener('input',apply);apply()
}
const found=$('#found')
if(found){
 const q=$('#q')
 q.value=new URLSearchParams(location.search).get('q')||''
 const change=()=>history.replaceState(null,'',q.value?'/search?q='+encodeURIComponent(q.value):'/search')
 q.addEventListener('input',change);q.form.onsubmit=e=>{e.preventDefault();change();q.dispatchEvent(new Event('input'))}
 found.textContent='Loading the catalog…'
 fetch('/assets/search.json').then(r=>r.json()).then(rows=>{
 paginate(found,rows.map(([name,id,path,line])=>({name,id:norm(id),number:id,path,line,key:norm([name,id,line].join(' '))})),q,24,row=>{
 const a=document.createElement('article')
 a.className='pcard';a.innerHTML='<h3><a></a></h3><p></p><p></p>'
 const link=a.querySelector('a');link.href=row.path;link.textContent=row.name
 a.children[1].textContent=row.line;a.children[2].textContent='Item #'+row.number;return a
 })
 }).catch(()=>found.textContent='Catalog unavailable. Reload this page to try again.')
}
const lists=document.querySelectorAll('.content .piece-grid:not(#found),.content .pieces:not(#pieces)')
for(const list of lists){
 if(list.children.length<=24)continue
 const bar=document.createElement('div'),field=document.createElement('input')
 bar.className='filter';field.type='search';field.placeholder='Filter by name or number';field.setAttribute('aria-label','Filter this list by name or item number')
 bar.append(field);list.before(bar)
 const rows=Array.from(list.children,node=>({node,key:norm(node.textContent)}))
 paginate(list,rows,field,list.matches('ul')?60:24,r=>r.node)
}
})()
const jumper=document.getElementById('jump')
if(jumper)jumper.addEventListener('change',()=>{if(jumper.value)location.hash=jumper.value})
