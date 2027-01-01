/* «Encuentra el error»: ejercicios de VHDL como los del examen y averías de banco. Los corrige app/ejercicios.py.
   op: pide(accion, datos) · lista() · md(texto) · pinta(codigo, fichero) · abre(proyecto, titulo) */
function crearEjercicios(op){
 const $=id=>document.getElementById(id),dlg=$('d-eje'),nav=$('eje-lista'),izq=$('eje-cod'),der=$('eje-der');
 const esc=s=>String(s??'').replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
 const cod=s=>esc(s).replace(/`([^`]+)`/g,'<code>$1</code>');
 const lee=id=>{try{return JSON.parse(localStorage.getItem('zl-eje:'+id)||'{}')}catch{return{}}},
  guarda=(id,o)=>{try{localStorage.setItem('zl-eje:'+id,JSON.stringify({...lee(id),...o}))}catch{}};
 let L=null,TIPOS={},DONDE={},cur=null,paso='a',linea=null,sol=null,ocupado=false;
 const PASOS=[['a','Marcar'],['b','Corregir'],['c','Cronograma']],num=x=>L.indexOf(x)+1,
  hechos=x=>{const h=lee(x.id).hecho||{};return x.clase=='banco'?(h.a?1:0):PASOS.filter(([p])=>h[p]).length},total=x=>x.clase=='banco'?1:3;
 function pintaLista(){const g=(c,t)=>`<h3>${t}</h3><ul>${L.filter(x=>x.clase==c).map(x=>{const h=hechos(x),n=total(x);
   return`<li><button type="button" data-id="${x.id}" aria-current="${x==cur}"><span>${num(x)}. ${esc(x.titulo)}</span>${h==n?'<span class="bien" aria-hidden="true">✓</span><span class="sr">, hecho</span>':h?`<small>${h} de ${n}</small>`:''}</button></li>`}).join('')}</ul>`;
  nav.innerHTML=g('examen','Como en el examen')+g('banco','Averías de banco')}
 const hecho=p=>{guarda(cur.id,{hecho:{...(lee(cur.id).hecho||{}),[p]:true}});pintaLista();pestanas()};
 const puntos=(j,bien)=>(j.puntos.length?`<p><strong>${j.ok?bien:`Cumple ${j.puntos.filter(x=>x.ok).length} de ${j.puntos.length}.`}</strong></p>`:'<p><strong>No se ha podido comprobar:</strong></p>')+'<ul>'
  +j.puntos.map(x=>fila(x.ok,x.texto,x.medida)).join('')+j.mensajes.map(m=>fila(false,(m.linea?`Línea ${m.linea}: `:'')+m.texto,'')).join('')+'</ul>';
 const fila=(ok,t,m)=>`<li class="${ok?'si':'no'}"><span class="i" aria-hidden="true">${ok?'✓':'✗'}</span><span><span class="sr">${ok?'Cumple':'No cumple'}: </span>${cod(t)}${m?`<small>${cod(m)}</small>`:''}</span></li>`;
 async function pide(b,r,accion,datos,fin){if(ocupado)return;ocupado=true;const x=cur;b.setAttribute('aria-disabled','true');if(r)r.innerHTML='<p>Comprobando…</p>';
  try{const j=await op.pide({id:x.id,accion,...datos});if(cur==x)fin(j)}catch(e){if(cur==x&&r)r.innerHTML=`<p class="no">No se pudo comprobar: ${esc(e?.message||e)}.</p>`}
  finally{ocupado=false;b.removeAttribute('aria-disabled')}}

 /* ---- código: a la izquierda; con marcas en el paso a, editable en el b ---- */
 function marcado(){const m=lee(cur.id).marcas||[],hl=op.pinta(cur.vhdl,cur.fichero).split('\n'),ls=cur.vhdl.replace(/\n$/,'').split('\n');
  return'<div class="eje-lin">'+ls.map((_,i)=>{const n=i+1,k=m.find(x=>x.linea==n),s=sol?.fallos.find(f=>f.lineas[0]==n),c=k?(k.estado=='bien'?'ok':'mal'):s?'ok':linea==n?'sel':'';
   let o=`<div class="l ${c}"><button type="button" class="nl" data-l="${n}" aria-label="Línea ${n}: ${esc(ls[i].trim()||'vacía')}" ${paso=='a'?`aria-expanded="${linea==n}"`:'disabled'}>${n}</button><code>${hl[i]||' '}</code></div>`;
   if(k)o+=`<div class="nota ${k.estado=='bien'?'ok':'mal'}">${k.estado=='bien'?'✓ '+esc(TIPOS[k.tipo])+'. '+cod(k.por_que):k.estado=='tipo'?'La línea es buena, pero el fallo no es «'+esc(TIPOS[k.tipo])+'».':'✗ «'+esc(TIPOS[k.tipo])+'»: aquí no está el fallo.'}</div>`;
   else if(s)o+=`<div class="nota ok">${esc(TIPOS[s.tipo])}. ${cod(s.por_que)}</div>`;
   if(linea==n&&paso=='a')o+=`<div class="pide"><label class="sr" for="eje-tipo">Tipo de fallo de la línea ${n}</label><select id="eje-tipo"><option value="">¿Qué tipo de fallo es?</option>${Object.entries(TIPOS).map(([k,t])=>`<option value="${k}">${esc(t)}</option>`).join('')}</select><button type="button" class="pri" id="eje-mar">Comprobar</button>${k?'<button type="button" id="eje-qui">Quitar</button>':''}</div>`;
   return o}).join('')+'</div>'}
 function editor(){izq.innerHTML='<div class="eje-ed"><div class="eje-num" aria-hidden="true"></div><div class="capas"><pre aria-hidden="true"></pre><textarea spellcheck="false" autocapitalize="off" autocomplete="off" aria-label="Código del ejercicio. Tab inserta espacios; pulsa Escape y después Tab para salir."></textarea></div></div>';
  const t=izq.querySelector('textarea'),p=izq.querySelector('pre'),n=izq.querySelector('.eje-num');let sale=false;
  const act=()=>{p.innerHTML=op.pinta(t.value,cur.fichero);n.textContent=t.value.split('\n').map((_,i)=>i+1).join('\n')};
  t.value=lee(cur.id).vhdl??cur.vhdl;act();
  t.oninput=()=>{act();guarda(cur.id,{vhdl:t.value})};
  t.onkeydown=e=>{if(e.key=='Escape'){sale=true;e.preventDefault();e.stopPropagation();return}if(e.key=='Tab'&&!sale&&!e.shiftKey){e.preventDefault();t.setRangeText('  ',t.selectionStart,t.selectionEnd,'end');t.oninput()}else if(e.key!='Tab')sale=false}}
 function pintaCod(){if(paso=='b')editor();else izq.innerHTML=marcado()}

 /* ---- cronograma ---- */
 function celda(f,i,v,est){const a=`data-f="${esc(f.nombre)}" data-i="${i}" class="cel ${f.clase} ${v===''?'va':''} ${est||''}"`,et=`${f.nombre}, ciclo ${i}`,m=est=='mal'?' (mal)':est=='bien'?' (bien)':'';
  return f.clase=='bit'?`<button type="button" ${a} data-v="${v}" aria-label="${esc(et)}: ${v===''?'sin rellenar':v}${m}"><span aria-hidden="true">${v===''?'':v}${est=='mal'?'<b>✗</b>':''}</span></button>`
   :`<span ${a}><select aria-label="${esc(et)}${m}"><option value=""></option>${f.opciones.map(o=>`<option value="${o}" ${o===v?'selected':''}>${o}</option>`).join('')}</select><span aria-hidden="true">${v===''?'…':f.clase=='estado'?esc(corto(f,v)):v}${est=='mal'?'<b>✗</b>':''}</span></span>`}
 /* Nombre del estado en 3-4 letras, sin que dos coincidan (SUENA1 y SUENA2: SUE1 y SUE2) */
 const corto=(f,v)=>{const d=v.match(/\d+$/);return d?v.slice(0,3)+d[0]:v.slice(0,3)};
 function cronograma(){const c=lee(cur.id),V=sol?sol.cronograma:c.celdas||{},M=sol?{}:c.crono||{},N=cur.ciclos,un=(v,i,a)=>`<span class="ond ${v?'uno':''} ${i&&a[i-1]!=v?'sube':''}"></span>`;
  const op_=cur.filas.filter(f=>f.clase=='estado').map(f=>f.opciones.map(o=>`<b>${corto(f,o)}</b> ${o}`).join(' · ')).join(' · ');
  return`<p class="ay">Es el circuito ya corregido. Las entradas cambian justo después del flanco de subida y cada columna es un ciclo. Pulsa una casilla de un bit para cambiarla entre 0 y 1; en las demás, elige de la lista.${op_?`<br>${op_}`:''}</p>
  <div class="scroll"><table class="cro" style="--n:${N}"><thead><tr><th scope="col"><span class="sr">Señal</span></th>${Array.from({length:N},(_,i)=>`<th scope="col">${i}</th>`).join('')}</tr></thead><tbody>
  <tr><th scope="row">clk</th>${'<td class="clk"><i></i></td>'.repeat(N)}</tr>
  ${cur.entradas.map(e=>`<tr><th scope="row">${e.nombre}</th>${e.valores.map((v,i,a)=>`<td>${e.bits?`<span class="bus">${v.toString(2).padStart(e.bits,'0')}</span>`:un(v,i,a)+`<span class="sr">${v}</span>`}</td>`).join('')}</tr>`).join('')}
  ${cur.filas.map(f=>`<tr class="res"><th scope="row">${f.nombre}</th>${Array.from({length:N},(_,i)=>`<td>${celda(f,i,V[f.nombre]?.[i]??'',M[f.nombre]?.[i])}</td>`).join('')}</tr>`).join('')}</tbody></table></div>`}
 function pon(f,i,v){const c=lee(cur.id),C=c.celdas||{},M=c.crono||{};(C[f]??=Array(cur.ciclos).fill(''))[i]=v;for(let k=0;k<cur.ciclos;k++)C[f][k]??='';if(M[f])M[f][i]='';guarda(cur.id,{celdas:C,crono:M});
  const td=[...der.querySelectorAll('.cel')].find(x=>x.dataset.f==f&&x.dataset.i==i).parentNode;td.innerHTML=celda(cur.filas.find(x=>x.nombre==f),i,v);td.querySelector('button,select').focus()}

 /* ---- panel derecho ---- */
 function pestanas(){const t=der.querySelector('.pes');if(!t)return;const h=lee(cur.id).hecho||{};
  t.innerHTML=PASOS.map(([p,n])=>`<button type="button" role="tab" id="eje-t-${p}" data-p="${p}" aria-controls="eje-panel" aria-selected="${p==paso}" tabindex="${p==paso?0:-1}">${p}) ${n}${h[p]?' <span class="bien" aria-hidden="true">✓</span><span class="sr">, hecho</span>':''}</button>`).join('')}
 function panel(){const q=$('eje-panel'),c=lee(cur.id);q.setAttribute('aria-labelledby','eje-t-'+paso);
  if(paso=='a'){const k=(c.marcas||[]).filter(m=>m.estado=='bien').length;
   q.innerHTML=`<p>El código tiene <strong>${cur.fallos} fallos</strong>. Pulsa el número de una línea que tenga uno y di de qué tipo es.</p><p class="eje-cta" role="status">${k==cur.fallos?'<strong class="bien">✓ Has encontrado todos.</strong> Sigue con «b) Corregir».':`Encontrados: ${k} de ${cur.fallos}.`}</p>${(c.marcas||[]).length?'<button type="button" id="eje-borra">Borrar las marcas</button>':''}`}
  else if(paso=='b')q.innerHTML='<p>Corrige el código de la izquierda, sin cambiar el nombre de la entidad ni sus puertos. Se simula durante 600 ciclos y se compara con lo que pide el enunciado.</p><p><button type="button" class="pri" id="eje-arr">Simular y comprobar</button> <button type="button" id="eje-ini">Volver al código inicial</button></p><div class="comp-res" role="status"></div>';
  else q.innerHTML=cronograma()+'<p><button type="button" class="pri" id="eje-cro">Comprobar el cronograma</button> <button type="button" id="eje-vac">Vaciar</button></p><div class="comp-res" role="status"></div>'}
 function banco(){const c=lee(cur.id);izq.innerHTML='';return`<p><button type="button" class="pri" id="eje-abre">Abrir el proyecto averiado</button></p><p class="ay">Se abre en el banco. Lo que tienes ahora se puede recuperar desde «Mensajes». Cuando lo hayas arreglado, vuelve aquí desde «Proyecto», «Encuentra el error».</p>
   <fieldset><legend>¿Dónde está el fallo?</legend>${Object.entries(DONDE).map(([k,t])=>`<label><input type="radio" name="eje-donde" value="${k}" ${c.donde==k?'checked':''}> ${esc(t)}</label>`).join('')}</fieldset>
   <p><button type="button" class="pri" id="eje-ban">Comprobar el proyecto abierto</button></p><div class="comp-res" role="status"></div>`}
 function abre(id,foco){cur=L.find(x=>x.id==id)||L[0];sol=null;linea=null;const h=lee(cur.id).hecho||{};paso=cur.clase=='banco'?'':(PASOS.find(([p])=>!h[p])||PASOS[0])[0];
  try{localStorage.setItem('zl-eje-ult',cur.id)}catch{}
  dlg.querySelector('.eje-cuerpo').classList.toggle('sin-cod',cur.clase=='banco');pintaLista();
  der.innerHTML=`<h2 tabindex="-1">${num(cur)}. ${esc(cur.titulo)}</h2><details open><summary>Enunciado</summary>${op.md(cur.enunciado)}</details>`+(cur.clase=='banco'?banco():'<div class="pes" role="tablist" aria-label="Partes del ejercicio"></div><div id="eje-panel" role="tabpanel"></div>');
  if(cur.clase!='banco'){pestanas();pintaCod();panel()}izq.scrollTop=der.scrollTop=0;$('eje-sol').textContent='Ver la solución';if(foco)der.querySelector('h2').focus()}
 function va(p,foco){paso=p;linea=null;pestanas();pintaCod();panel();if(foco)$('eje-t-'+p).focus()}

 nav.addEventListener('click',e=>{const b=e.target.closest('button');if(b)abre(b.dataset.id,true)});
 izq.addEventListener('click',e=>{const n=e.target.closest('.nl');
  if(n&&paso=='a'){const l=+n.dataset.l,y=izq.scrollTop;linea=linea==l?null:l;pintaCod();izq.scrollTop=y;(linea?$('eje-tipo'):izq.querySelector(`[data-l="${l}"]`)).focus({preventScroll:true});return}
  if(e.target.id=='eje-qui'){const l=linea;guarda(cur.id,{marcas:(lee(cur.id).marcas||[]).filter(m=>m.linea!=l)});linea=null;pintaCod();panel();izq.querySelector(`[data-l="${l}"]`).focus()}
  if(e.target.id=='eje-mar'){const t=$('eje-tipo'),l=linea;if(!t.value)return t.focus();
   const ms=[...(lee(cur.id).marcas||[]).filter(m=>m.linea!=l),{linea:l,tipo:t.value}];
   pide(e.target,null,'marca',{marcas:ms.slice(-12)},j=>{const y=izq.scrollTop,z=ms.slice(-12).map((m,i)=>({...m,estado:j.marcas[i].estado,por_que:j.marcas[i].por_que}));
    /* dos líneas del mismo fallo no cuentan dos veces */
    const v=new Set(),u=z.filter(m=>m.estado!='bien'||!v.has(m.por_que)&&v.add(m.por_que));
    guarda(cur.id,{marcas:u});linea=null;if(j.ok)hecho('a');pintaCod();panel();izq.scrollTop=y;izq.querySelector(`[data-l="${l}"]`).focus({preventScroll:true})})}});
 der.addEventListener('click',e=>{const b=e.target.closest('button');if(!b)return;const r=der.querySelector('.comp-res');
  if(b.dataset.p)return va(b.dataset.p,true);
  if(b.classList.contains('cel')){if(!sol)pon(b.dataset.f,+b.dataset.i,b.dataset.v=='0'?'1':'0');return}
  switch(b.id){
   case'eje-borra':guarda(cur.id,{marcas:[]});linea=null;pintaCod();panel();$('eje-t-a').focus();break;
   case'eje-ini':guarda(cur.id,{vhdl:undefined});pintaCod();r.innerHTML='<p>Código inicial recuperado.</p>';break;
   case'eje-arr':pide(b,r,'arregla',{vhdl:izq.querySelector('textarea').value},j=>{r.innerHTML=puntos(j,'Corregido: hace lo que pide el enunciado.');if(j.ok&&!sol)hecho('b')});break;
   case'eje-vac':sol=null;guarda(cur.id,{celdas:{},crono:{}});panel();$('eje-vac').focus();break;
   case'eje-cro':if(sol)break;pide(b,r,'cronograma',{celdas:lee(cur.id).celdas||{}},j=>{guarda(cur.id,{crono:j.celdas});if(j.ok)hecho('c');panel();const q=der.querySelector('.comp-res'),mal=Object.entries(j.celdas).flatMap(([f,v])=>v.map((x,i)=>x=='mal'?[f,i]:null).filter(Boolean));
     q.innerHTML=j.ok?'<p><strong>✓ Cronograma completo y correcto.</strong></p>':`<p><strong>${j.bien} de ${j.total} casillas bien.</strong> ${mal.length?`Revisa ${mal.slice(0,1).map(([f,i])=>`<code>${esc(f)}</code> en el ciclo ${i}`)}${mal.length>1?` y ${mal.length-1==1?'otra casilla':`otras ${mal.length-1} casillas`}`:''}.`:'Las que faltan están vacías.'}</p>`;$('eje-cro').focus()});break;
   case'eje-abre':pide(b,r,'proyecto',{},p=>{r.innerHTML='';dlg.close();op.abre(p,cur.titulo)});break;
   case'eje-ban':{const d=der.querySelector('[name=eje-donde]:checked')?.value;r.innerHTML='';pide(b,r,'comprueba',{proyecto:op.proyecto(),donde:d||''},j=>{
     r.innerHTML=puntos(j,'El proyecto funciona.')+(j.ok?`<p>${j.donde?'<strong class="bien">✓ Y el fallo estaba donde has dicho.</strong>':d?'<strong class="no">✗ Pero el fallo no estaba donde has dicho.</strong>':'<strong>Di también dónde estaba el fallo y vuelve a comprobar.</strong>'}${d?' '+cod(j.por_que):''}</p>`:'');
     if(j.ok&&j.donde)hecho('a')})}}});
 der.addEventListener('change',e=>{const c=e.target.closest('.cel');if(c&&!sol)pon(c.dataset.f,+c.dataset.i,e.target.value);if(e.target.name=='eje-donde')guarda(cur.id,{donde:e.target.value})});
 der.addEventListener('keydown',e=>{const t=e.target.closest('[role=tab]');
  if(t){const k=PASOS.findIndex(([p])=>p==paso),d={ArrowRight:1,ArrowLeft:-1}[e.key];if(d){e.preventDefault();va(PASOS[(k+d+3)%3][0],true)}return}
  /* en el cronograma, las flechas mueven entre casillas de un bit y 0 y 1 escriben el valor */
  const c=e.target.closest('button.cel');if(!c)return;const f=c.dataset.f,i=+c.dataset.i;
  if((e.key=='0'||e.key=='1')&&!sol){e.preventDefault();pon(f,i,e.key);if(i+1<cur.ciclos)foco(f,i+1);return}
  if((e.key=='Delete'||e.key=='Backspace')&&!sol){e.preventDefault();return pon(f,i,'')}
  const k=cur.filas.findIndex(x=>x.nombre==f),m={ArrowLeft:[0,-1],ArrowRight:[0,1],ArrowUp:[-1,0],ArrowDown:[1,0]}[e.key];if(m){e.preventDefault();const g=cur.filas[k+m[0]];if(g)foco(g.nombre,i+m[1])}});
 const foco=(f,i)=>[...der.querySelectorAll('.cel')].find(x=>x.dataset.f==f&&x.dataset.i==i)?.closest('td').querySelector('button,select')?.focus();
 $('eje-sol').onclick=e=>{const b=e.currentTarget;if(sol){sol=null;b.textContent='Ver la solución';if(cur.clase=='banco')der.querySelector('.comp-res').innerHTML='';else va(paso);return}
  pide(b,null,'solucion',{},j=>{b.textContent='Ocultar la solución';
   if(cur.clase=='banco'){sol=j;der.querySelector('.comp-res').innerHTML=`<p><strong>${esc(DONDE[j.donde])}.</strong> ${cod(j.por_que)}</p>`;return}
   sol=j;linea=null;panel();if(paso=='b'){const t=izq.querySelector('textarea'),v=lee(cur.id).vhdl;t.value=j.vhdl;t.oninput();guarda(cur.id,{vhdl:v});t.readOnly=true}else pintaCod()})};
 $('eje-ocu').onclick=e=>{const o=dlg.querySelector('.eje-cuerpo').classList.toggle('sin-lista');e.currentTarget.textContent=o?'Ver la lista':'Ocultar la lista';e.currentTarget.setAttribute('aria-expanded',!o)};
 $('eje-cierra').onclick=()=>dlg.close();
 return{async muestra(){if(!dlg.open)dlg.showModal();if(!L){nav.innerHTML='<p>Cargando…</p>';try{const j=await op.lista();L=j.ejercicios;TIPOS=j.tipos;DONDE=j.donde}catch(e){nav.innerHTML='';der.innerHTML=`<p class="no">No se pudieron cargar los ejercicios: ${esc(e?.message||e)}.</p>`;return}
   abre(localStorage.getItem('zl-eje-ult'))}}}
}
