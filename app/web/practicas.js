/* Prácticas y retos: lista los enunciados de app/enunciados (Markdown), los muestra y corrige sus cuestionarios.
   Formato del Markdown y de los cuestionarios: ver app/enunciados/README.md. */
function crearPracticas(op={}){
 const $=id=>document.getElementById(id),dlg=$('d-pra'),lista=$('pra-lista'),art=$('pra-art');art.setAttribute('aria-label','Texto de la guía');
 const esc=t=>String(t).replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
 let docs=[],actual=null,plVista=null;
 const PL=()=>op.placa?.()||'zybo',NOMPL={zybo:'Zybo Z7-10',nexys4:'Nexys 4',nexys4ddr:'Nexys 4 DDR'};
 const placasDe=d=>(d?.placas||'zybo').split(',').map(x=>x.trim()).filter(Boolean);
 /* lo que cambia con la placa: bloques «::: zybo», «::: nexys» (las dos Nexys), «::: nexys4» o «::: nexys4ddr» (sin otros ::: dentro)
    y en línea «{{Zybo|Nexys}}» o «{{Zybo|Nexys 4|Nexys 4 DDR}}» */
 const variante=(txt,pl)=>{const k=pl=='nexys4ddr'?2:pl.startsWith('nexys')?1:0,vale=q=>q==pl||(q=='nexys'&&k>0);
  return txt.replace(/\r/g,'').replace(/^:::\s*(zybo|nexys|nexys4|nexys4ddr)\s*\n([\s\S]*?)\n:::\s*$/gm,(m,q,b)=>vale(q)?b:'').replace(/\{\{([^{}]*\|[^{}]*)\}\}/g,(m,x)=>{const v=x.split('|');return v[Math.min(k,v.length-1)]})};
 const inl=t=>esc(t).replace(/`([^`]+)`/g,'<code>$1</code>').replace(/\*\*([^*]+)\*\*/g,'<strong>$1</strong>').replace(/(^|[^*])\*([^*\s][^*]*)\*/g,'$1<em>$2</em>')
  .replace(/\[([^\]]+)\]\(((?:https?:\/\/|#)[^)\s]+)\)/g,(m,a,u)=>u[0]=='#'?`<a href="${u}">${a}</a>`:`<a href="${u}" target="_blank" rel="noopener">${a} <span class="sr">(se abre en otra pestaña)</span></a>`);
 /* cuestionario: "? pregunta", "- [ ] opción" / "- [x] correcta", "= valor ±tolerancia unidad", "> explicación" */
 function test(lin,n,titulo){const P=[];let q=null;
  for(const l of lin){let m;
   if(m=l.match(/^\?\s*(.+)/))P.push(q={t:m[1],o:[],ok:[],num:null,ex:''});
   else if(q&&(m=l.match(/^-\s*\[( |x|X)\]\s*(.+)/))){if(m[1]!=' ')q.ok.push(q.o.length);q.o.push(m[2])}
   else if(q&&(m=l.match(/^=\s*(-?[\d.,]+(?:e-?\d+)?)\s*(?:±\s*([\d.,]+))?\s*(.*)$/)))q.num={v:+m[1].replace(',','.'),tol:m[2]!=null?+m[2].replace(',','.'):Math.abs(+m[1].replace(',','.'))*0.01||1e-9,u:m[3].trim()};
   else if(q&&(m=l.match(/^>\s*(.*)/)))q.ex+=(q.ex?' ':'')+m[1]}
  const id=`${actual}:${n}`;
  return`<form class="test" data-test="${esc(id)}" data-n="${n}"><h3>${inl(titulo||'Cuestionario')}</h3><p class="sub">Autocorregido: marca tus respuestas y pulsa «Corregir». Se guardan en este navegador.</p>${P.map((q,i)=>`<fieldset data-q="${i}" data-ok="${q.ok.join(',')}"${q.num?` data-v="${q.num.v}" data-tol="${q.num.tol}"`:''}><legend>${i+1}. ${inl(q.t)}</legend>${q.num?`<label>Respuesta <input type="text" inputmode="decimal" name="q${i}" autocomplete="off">${q.num.u?' '+esc(q.num.u):''}</label>`:q.o.map((o,j)=>`<label><input type="${q.ok.length>1?'checkbox':'radio'}" name="q${i}" value="${j}"> ${inl(o)}</label>`).join('')}${q.ok.length>1?'<p class="sub">Puede haber varias correctas.</p>':''}<p class="res" aria-live="polite"></p>${q.ex?`<p class="expl" hidden>${inl(q.ex)}</p>`:''}</fieldset>`).join('')}<div class="botones"><button type="submit">Corregir</button><button type="button" data-borra>Borrar respuestas</button></div><p class="nota" aria-live="polite"></p></form>`}
 function md(txt){txt=txt.replace(/^---\n[\s\S]*?\n---\n/,'');const L=txt.replace(/\r/g,'').split('\n');let o='',i=0,nt=0;
  const para=[];const cierra=()=>{if(para.length){o+=`<p>${inl(para.join(' '))}</p>`;para.length=0}};
  while(i<L.length){const l=L[i];let m;
   if(/^```/.test(l)){cierra();const b=[];i++;while(i<L.length&&!/^```/.test(L[i]))b.push(L[i++]);i++;o+=`<div class="cod"><button type="button" class="cp-cod" aria-label="Copiar el código">Copiar</button><pre><code>${esc(b.join('\n'))}</code></pre></div>`;continue}
   if(m=l.match(/^:::\s*comprueba\s+([a-z0-9-]+)\s*(.*)$/)){cierra();i++;while(i<L.length&&!/^:::\s*$/.test(L[i]))i++;i++;
    o+=`<section class="comp" aria-label="Comprobación${m[2]?' del '+esc(m[2]):''}"><button type="button" data-comp="${esc(m[1])}">Comprobar${m[2]?' '+esc(m[2]):''}</button> <small>Simula el proyecto que tienes abierto y mide si cumple lo que se pide.</small><div class="comp-res" role="status"></div></section>`;continue}
   if(m=l.match(/^:::\s*(test|nota|aviso)\s*(.*)$/)){cierra();const b=[];i++;while(i<L.length&&!/^:::\s*$/.test(L[i]))b.push(L[i++]);i++;o+=m[1]=='test'?test(b,nt++,m[2]):`<aside class="${m[1]}"><strong>${m[1]=='nota'?'Nota':'Atención'}${m[2]?': '+inl(m[2]):''}</strong>${md(b.join('\n'))}</aside>`;continue}
   if(m=l.match(/^(#{1,4})\s+(.*)/)){cierra();const h=Math.min(6,m[1].length+1),id=m[2].toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g,'').replace(/[^a-z0-9]+/g,'-');o+=`<h${h} id="${id}">${inl(m[2])}</h${h}>`;i++;continue}
   if(/^\|/.test(l)){cierra();const f=[];while(i<L.length&&/^\|/.test(L[i]))f.push(L[i++]);const c=r=>r.replace(/^\||\|$/g,'').split('|').map(x=>x.trim());const sep=f[1]&&/^[\s|:-]+$/.test(f[1]);o+=`<table>${sep?`<thead><tr>${c(f[0]).map(x=>`<th scope="col">${inl(x)}</th>`).join('')}</tr></thead>`:''}<tbody>${f.slice(sep?2:0).map(r=>`<tr>${c(r).map(x=>`<td>${inl(x)}</td>`).join('')}</tr>`).join('')}</tbody></table>`;continue}
   if(/^\s*([-*]|\d+\.)\s+/.test(l)){cierra();const lista=(ind)=>{const ord=/^\s*\d+\./.test(L[i]);let h=`<${ord?'ol':'ul'}>`;while(i<L.length&&(m=L[i].match(/^(\s*)([-*]|\d+\.)\s+(.*)/))&&m[1].length>=ind){if(m[1].length>ind){h=h.replace(/<\/li>$/,'')+lista(m[1].length)+'</li>';continue}let t=m[3];i++;while(i<L.length&&/^\s{2,}\S/.test(L[i])&&!/^\s*([-*]|\d+\.)\s+/.test(L[i]))t+=' '+L[i++].trim();h+=`<li>${inl(t)}</li>`}return h+`</${ord?'ol':'ul'}>`};o+=lista(l.match(/^\s*/)[0].length);continue}
   if(m=l.match(/^>\s?(.*)/)){cierra();const b=[];while(i<L.length&&(m=L[i].match(/^>\s?(.*)/))){b.push(m[1]);i++}o+=`<blockquote>${md(b.join('\n'))}</blockquote>`;continue}
   if(!l.trim()){cierra();i++;continue}
   para.push(l.trim());i++}
  cierra();return o}
 const clave=f=>'zl-test:'+f.dataset.test;
 function carga(f){try{const v=JSON.parse(localStorage.getItem(clave(f))||'{}');for(const fs of f.querySelectorAll('fieldset')){const r=v[fs.dataset.q];if(r==null)continue;for(const e of fs.querySelectorAll('input'))if(e.type=='text')e.value=r;else e.checked=[].concat(r).includes(e.value)}}catch{}}
 function corrige(f){let bien=0;const v={},fs=[...f.querySelectorAll('fieldset')];
  for(const q of fs){const ins=[...q.querySelectorAll('input')];let ok;
   if(q.dataset.v!=null){const t=ins[0].value.trim().replace(',','.');v[q.dataset.q]=ins[0].value;ok=t!==''&&Math.abs(+t-+q.dataset.v)<=+q.dataset.tol}
   else{const s=ins.filter(e=>e.checked).map(e=>e.value);v[q.dataset.q]=s;ok=s.sort().join(',')==q.dataset.ok.split(',').sort().join(',')}
   bien+=ok;q.classList.toggle('bien',ok);q.classList.toggle('mal',!ok);q.querySelector('.res').textContent=ok?'✓ Correcta':'✗ Incorrecta';const e=q.querySelector('.expl');if(e)e.hidden=false}
  localStorage.setItem(clave(f),JSON.stringify(v));localStorage.setItem('zl-nota:'+f.dataset.test,bien+'/'+fs.length);f.querySelector('.nota').textContent=`Resultado: ${bien} de ${fs.length} (${Math.round(bien/fs.length*100)} %)`;cuestionarios()}
 /* Progreso de cada guía, en este navegador: «q» cuestionarios aprobados (todas las preguntas bien) y «h» hecha (la marca el alumno) */
 const prog=id=>{try{return JSON.parse(localStorage.getItem('zl-guia:'+id)||'{}')}catch{return{}}},
  guarda=(id,o)=>localStorage.setItem('zl-guia:'+id,JSON.stringify({...prog(id),...o})),
  estado=id=>{const g=prog(id);return g.h?'h':g.q?'q':''},
  ICO={h:['✓','hecha'],q:['◐','cuestionario aprobado'],'':['○','sin empezar']};
 function cuestionarios(){const fs=[...art.querySelectorAll('form.test')];if(!actual||!fs.length)return;let b=0,t=0,r=0,todos=true;
  for(const f of fs){const n=(localStorage.getItem('zl-nota:'+f.dataset.test)||'').split('/');if(n.length<2){todos=false;t+=f.querySelectorAll('fieldset').length;continue}r++;b+=+n[0];t+=+n[1];if(n[0]!=n[1])todos=false}
  guarda(actual,{q:todos,b,t,r});barra();pintaLista()}
 function barra(){const e=art.querySelector('.g-estado');if(!e)return;const g=prog(actual),hay=art.querySelector('form.test'),s=estado(actual);
  e.querySelector('.g-txt').innerHTML=`<span class="g-ic ${s}" aria-hidden="true">${ICO[s][0]}</span> `+(!hay?'Esta guía no tiene cuestionario.':g.q?`Cuestionario aprobado (${g.b} de ${g.t})`:g.r?`Cuestionario: ${g.b} de ${g.t} bien (se aprueba con todas bien)`:'Cuestionario sin hacer');e.querySelector('input').checked=!!g.h}
 art.addEventListener('submit',e=>{e.preventDefault();corrige(e.target)});
 art.addEventListener('change',e=>{if(!e.target.matches('.g-hecha'))return;guarda(actual,{h:e.target.checked});barra();pintaLista()});
 art.addEventListener('click',async e=>{const co=e.target.closest('[data-comp]');if(co)return compHito(co);const cp=e.target.closest('.cp-cod');if(cp){const t=cp.nextElementSibling.textContent;let ok=true;try{await navigator.clipboard.writeText(t)}catch{ok=false;getSelection().selectAllChildren(cp.nextElementSibling)}cp.textContent=ok?'Copiado':'Pulsa Ctrl+C';setTimeout(()=>cp.textContent='Copiar',1500);return}const sb=e.target.closest('[data-solucion]');if(sb){try{const j=await trae('/api/solucion_guia?id='+encodeURIComponent(sb.dataset.solucion)+'&placa='+encodeURIComponent(sb.dataset.placa),{},true);op.partida?.(j,docs.find(x=>x.id==sb.dataset.solucion),true);dlg.close()}catch(x){if(sb.nextElementSibling?.matches('[role=alert]'))sb.nextElementSibling.remove();sb.insertAdjacentHTML('afterend',` <small role="alert">No se pudo cargar la solución${x?.message?': '+esc(x.message):''}.</small>`)}return}const pb=e.target.closest('[data-partida]');if(pb){try{const pl=pb.dataset.placa,j=await trae('/enunciados/'+pb.dataset.partida+(pl&&pl!='zybo'?'.'+pl:'')+'.json',{},true);op.partida?.(j,docs.find(x=>x.id==pb.dataset.partida));dlg.close()}catch(x){if(pb.nextElementSibling?.matches('[role=alert]'))pb.nextElementSibling.remove();pb.insertAdjacentHTML('afterend',` <small role="alert">No se pudo cargar el proyecto de partida${x?.message?': '+esc(x.message):''}.</small>`)}return}if(!e.target.matches('[data-borra]'))return;const f=e.target.form;localStorage.removeItem(clave(f));localStorage.removeItem('zl-nota:'+f.dataset.test);f.reset();for(const q of f.querySelectorAll('fieldset')){q.classList.remove('bien','mal');q.querySelector('.res').textContent='';const x=q.querySelector('.expl');if(x)x.hidden=true}f.querySelector('.nota').textContent='';cuestionarios()});
 async function abre(id){actual=id;plVista=PL();for(const b of lista.querySelectorAll('button[data-id]')){b.setAttribute('aria-current',b.dataset.id==id?'true':'false');if(b.dataset.id==id)b.closest('details')?.setAttribute('open','')}art.innerHTML='<p>Cargando…</p>';
  try{const r=await fetch('/enunciados/'+id+'.md');if(!r.ok)throw 0;const doc=docs.find(x=>x.id==id),pl=PL(),vale=placasDe(doc).includes(pl),plp=vale?pl:placasDe(doc)[0];
   const lista=placasDe(doc).map(x=>NOMPL[x]||x),y=l=>l.length>1?l.slice(0,-1).join(', ')+' y la '+l[l.length-1]:l[0];
   const aviso=!vale?`<p class="sub">Esta guía es para la <strong>${esc(y(lista))}</strong>${lista.length>1?`: ves la versión de la ${esc(NOMPL[plp]||plp)},`:''} y su proyecto de partida cambia a esa placa.</p>`:(lista.length>1?`<p class="sub">Versión para la <strong>${esc(NOMPL[plp]||plp)}</strong>. Para ver la de otra placa, cámbiala en el banco y vuelve a abrir la guía.</p>`:'');
   op.abierta?.(doc);$('pra-pes').hidden=false;art.innerHTML=`<div class="g-estado"><span class="g-txt"></span><label><input type="checkbox" class="g-hecha"> La he terminado</label></div>`+aviso+(doc?.partida?`<p class="partida"><button type="button" data-partida="${esc(id)}" data-placa="${esc(plp)}">Abrir el proyecto de partida${placasDe(doc).length>1?' ('+esc(NOMPL[plp]||plp)+')':''}</button> ${op.profesor?.()?` <button type="button" data-solucion="${esc(id)}" data-placa="${esc(plp)}">Cargar la solución (profesor)</button>`:''} <small>Sustituye el proyecto abierto; después podrás volver a él desde los mensajes.</small></p>`:'')+md(variante(await r.text(),vale?pl:plp));art.querySelectorAll('form.test').forEach(carga);cuestionarios();barra();art.scrollTop=0;const h=art.querySelector('h2');if(h){h.tabIndex=-1;h.focus()}}catch{art.innerHTML='<p>No se pudo cargar el enunciado.</p>'}}
 const GRUPOS=[['hw','Solo hardware (VHDL)'],['nexys','Periféricos de la Nexys (VHDL)'],['sw','Solo software (C)'],['mixto','Diseño mixto (hardware y software)'],['plantilla','Para el profesorado']],grupo=x=>x.tipo=='plantilla'?'plantilla':x.itinerario||'mixto';
 /* Menú: un plegable por itinerario con su progreso; abierto el de la guía actual y los que abra el alumno */
 function pintaLista(){if(!docs.length){lista.innerHTML='<p>No hay enunciados.</p>';return}
  const abiertos=new Set([...lista.querySelectorAll('details[open]')].map(d=>d.dataset.g)),cur=docs.find(x=>x.id==actual),ga=cur?grupo(cur):'hw',num=x=>x.codigo?+x.codigo.replace(/\D/g,''):1e9;
  lista.innerHTML=GRUPOS.map(([t,n])=>{const d=docs.filter(x=>grupo(x)==t).sort((a,b)=>num(a)-num(b)||(a.id<b.id?-1:1));if(!d.length)return'';const h=d.filter(x=>estado(x.id)=='h').length;
   return`<details data-g="${t}"${abiertos.has(t)||t==ga?' open':''}><summary><span class="g-nom">${n}</span><small>${h} de ${d.length} hechas</small><span class="g-bar" aria-hidden="true"><i style="width:${h/d.length*100}%"></i></span></summary><ul>${d.map(x=>{const s=estado(x.id),de=[x.nivel,x.duracion].filter(Boolean).join(' · ');
    return`<li><button type="button" data-id="${esc(x.id)}" aria-current="${x.id==actual}" title="${esc((x.codigo?x.codigo+'. ':'')+x.titulo+(de?' ('+de+')':''))}"><span class="g-ic ${s}" aria-hidden="true">${ICO[s][0]}</span>${x.codigo?`<b>${esc(x.codigo)}</b>`:''}<span class="g-tit">${esc(x.titulo)}</span><span class="sr">, ${ICO[s][1]}${de?', '+esc(de):''}</span></button></li>`}).join('')}</ul></details>`}).join('')}
 /* Comprobación de un hito: el servidor simula el proyecto abierto (app/comprueba.py) y devuelve qué cumple y qué ha medido */
 async function compHito(b){const r=b.closest('.comp').querySelector('.comp-res');if(b.disabled)return;
  if(op.defensa?.()){r.innerHTML='<p><strong>Comprobación desactivada.</strong> El proyecto abierto es de una defensa o un examen: mide tú con los instrumentos.</p>';return}
  for(const x of art.querySelectorAll('[data-comp]'))x.disabled=true;r.innerHTML='<p>Comprobando… puede tardar un minuto.</p>';
  const f=(c,i,e,t,m)=>`<li class="${c}"><span class="i" aria-hidden="true">${i}</span><span><span class="sr">${e}: </span>${esc(t)}${m?`<small>${esc(m)}</small>`:''}</span></li>`;
  try{const j=await op.comprueba(b.dataset.comp),P=j.puntos,n=P.filter(x=>x.ok!==null),k=n.filter(x=>x.ok).length;
   r.innerHTML=(P.length?`<p><strong>${j.ok?'Cumple todo lo que se comprueba.':`Cumple ${k} de ${n.length}.`}</strong></p>`:'<p><strong>No se ha podido comprobar:</strong></p>')+'<ul>'+P.map(x=>x.ok===null?f('dato','·','Dato',x.texto,x.medida):x.ok?f('si','✓','Cumple',x.texto,x.medida):f('no','✗','No cumple',x.texto,x.medida)).join('')+j.mensajes.map(m=>f('no','✗',m.origen||'Error',(m.fichero?m.fichero+(m.linea?', línea '+m.linea:'')+': ':'')+m.texto,'')).join('')+'</ul>'}
  catch(x){r.innerHTML=`<p class="no">No se pudo comprobar: ${esc(x?.message||x)}.</p>`}
  for(const x of art.querySelectorAll('[data-comp]'))x.disabled=false;b.focus({preventScroll:true})}
 const cuerpo=dlg.querySelector('.pra-cuerpo');
 function enPestana(v){if(art.parentNode!=v)v.append(art)}
 async function muestra(){if(art.parentNode!=cuerpo)cuerpo.append(art);if(!dlg.open)dlg.showModal();if(!docs.length){try{docs=await(await fetch('/api/enunciados')).json()}catch{docs=[]}
   pintaLista()}
  if(actual&&plVista!=PL())abre(actual);
  if(!actual&&docs[0])abre(docs.find(x=>grupo(x)=='hw')?.id||docs[0].id)}
 lista.addEventListener('click',e=>{const b=e.target.closest('button[data-id]');if(b)abre(b.dataset.id)});
 $('pra-cierra').onclick=()=>dlg.close();
 $('pra-pes').onclick=()=>{dlg.close();op.pestana?.()};
 $('gui-otra').onclick=()=>muestra();
 dlg.addEventListener('close',()=>{if(!$('t-gui')?.hidden&&$('t-gui').getAttribute('aria-selected')=='true')enPestana($('v-gui'))});
 return{muestra,md,enPestana}
}
