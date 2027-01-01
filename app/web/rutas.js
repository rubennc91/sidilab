/* Rutas de cables ortogonales con curvas suaves, para el diagrama y el banco.
   A* en una rejilla: cada paso cuesta 1, cada giro más, atravesar un objeto mucho más (se permite si no hay otra salida),
   ir encima de otro cable (salvo si comparten extremo) bastante y cruzarlo un poco. Así los cables rodean los objetos,
   no se montan unos sobre otros y se cruzan lo menos posible. */
/* Petición al servidor. Si no contesta, cada navegador da un texto distinto («Failed to fetch», «NetworkError…»): aquí se explica.
   Con «datos», comprueba además la respuesta y devuelve el JSON o lanza el error que explica el servidor. */
async function trae(u,o,datos){let r;try{r=await fetch(u,o)}catch{throw Error('SiDiLab no responde. Comprueba que su ventana negra sigue abierta; si se ha cerrado, vuelve a abrir SiDiLab y recarga la página')}
 if(!datos)return r;let j;try{j=await r.json()}catch{throw Error(`respuesta no válida del servidor (código ${r.status})`)}if(!r.ok)throw Error(j.error||`error ${r.status} del servidor`);return j}
function enrutador(W, H, g) {
  const C = Math.ceil(W / g) + 1, F = Math.ceil(H / g) + 1, N = C * F;
  const obs = new Uint8Array(N), ocH = new Map(), ocV = new Map();
  const GIRO = 6, OBJ = 40, ENCIMA = 14, CRUCE = 3;
  const DX = [1, 0, -1, 0], DY = [0, 1, 0, -1];
  const celda = (x, y) => [Math.max(0, Math.min(C - 1, Math.round(x / g))), Math.max(0, Math.min(F - 1, Math.round(y / g)))];
  // en cada celda, los extremos de cada cable que pasa; es ajeno el que no comparte ninguno con el cable que se busca
  const ajena = (m, i, nets) => { const s = m.get(i); if (!s) return false; for (const q of s) if (!q.some(n => nets.includes(n))) return true; return false };
  const marca = (m, i, nets) => { let s = m.get(i); if (!s) m.set(i, s = new Set()); s.add(nets) };

  function obstaculo(x, y, w, h, m = 0) {
    const c0 = Math.max(0, Math.ceil((x - m) / g)), c1 = Math.min(C - 1, Math.floor((x + w + m) / g));
    const f0 = Math.max(0, Math.ceil((y - m) / g)), f1 = Math.min(F - 1, Math.floor((y + h + m) / g));
    for (let f = f0; f <= f1; f++) for (let c = c0; c <= c1; c++) obs[f * C + c] = 1;
  }

  /* a y b: puntos [x, y] ya fuera de los objetos; da: dirección de salida de a (0 der., 1 abajo, 2 izq., 3 arriba);
     nets: nombres de los extremos (los cables que comparten uno pueden ir juntos). Devuelve los vértices. */
  function ruta(a, b, da, nets) {
    const [ca, fa] = celda(...a), [cb, fb] = celda(...b), M = 45;
    const x0 = Math.max(0, Math.min(ca, cb) - M), x1 = Math.min(C - 1, Math.max(ca, cb) + M);
    const y0 = Math.max(0, Math.min(fa, fb) - M), y1 = Math.min(F - 1, Math.max(fa, fb) + M);
    const coste = new Float64Array(N * 4).fill(Infinity), padre = new Int32Array(N * 4).fill(-1);
    const heap = [], push = (f, s) => { heap.push([f, s]); let i = heap.length - 1; while (i) { const p = (i - 1) >> 1; if (heap[p][0] <= heap[i][0]) break; [heap[p], heap[i]] = [heap[i], heap[p]]; i = p } };
    const pop = () => { const r = heap[0], u = heap.pop(); if (heap.length) { heap[0] = u; let i = 0; for (;;) { const l = 2 * i + 1, d = l + 1; let m = i; if (l < heap.length && heap[l][0] < heap[m][0]) m = l; if (d < heap.length && heap[d][0] < heap[m][0]) m = d; if (m == i) break; [heap[m], heap[i]] = [heap[i], heap[m]]; i = m } } return r };
    const h = (c, f) => Math.abs(c - cb) + Math.abs(f - fb);
    const s0 = (fa * C + ca) * 4 + (da ?? 0);
    coste[s0] = 0; push(h(ca, fa), s0);
    let fin = -1;
    while (heap.length) {
      const [, s] = pop(), i = s >> 2, d = s & 3, c = i % C, f = (i / C) | 0;
      if (c == cb && f == fb) { fin = s; break }
      const k = coste[s];
      for (let e = 0; e < 4; e++) {
        if (e == ((d + 2) & 3)) continue;
        const nc = c + DX[e], nf = f + DY[e];
        if (nc < x0 || nc > x1 || nf < y0 || nf > y1) continue;
        const j = nf * C + nc, hz = e % 2 == 0;
        let w = 1 + (e != d ? GIRO : 0) + (obs[j] && !(nc == cb && nf == fb) ? OBJ : 0);
        if (ajena(hz ? ocH : ocV, j, nets)) w += ENCIMA;
        if (ajena(hz ? ocV : ocH, j, nets)) w += CRUCE;
        const t = j * 4 + e;
        if (k + w < coste[t]) { coste[t] = k + w; padre[t] = s; push(k + w + h(nc, nf), t) }
      }
    }
    let celdas = [];
    if (fin < 0) celdas = [[ca, fa], [cb, fb]];
    else { for (let s = fin; s >= 0; s = padre[s]) { const i = s >> 2; celdas.push([i % C, (i / C) | 0]) } celdas.reverse() }
    for (let n = 1; n < celdas.length; n++) {
      const [pc, pf] = celdas[n - 1], [c, f] = celdas[n], hz = pf == f;
      marca(hz ? ocH : ocV, pf * C + pc, nets); marca(hz ? ocH : ocV, f * C + c, nets);
    }
    let p = celdas.map(([c, f]) => [c * g, f * g]);
    p = simplifica(p);
    // ajusta los extremos a los puntos exactos sin perder la ortogonalidad
    if (p.length < 2) p = [a, b];
    else {
      if (p.length == 2) { p = p[0][1] == p[1][1] ? [p[0], [(p[0][0] + p[1][0]) / 2, p[0][1]], [(p[0][0] + p[1][0]) / 2, p[1][1]], p[1]] : [p[0], [p[0][0], (p[0][1] + p[1][1]) / 2], [p[1][0], (p[0][1] + p[1][1]) / 2], p[1]] }
      const n = p.length - 1;
      if (p[0][1] == p[1][1]) p[1] = [p[1][0], a[1]]; else p[1] = [a[0], p[1][1]];
      if (p[n - 1][1] == p[n][1]) p[n - 1] = [p[n - 1][0], b[1]]; else p[n - 1] = [b[0], p[n - 1][1]];
      p[0] = a; p[n] = b;
    }
    return simplifica(p);
  }
  return { obstaculo, ruta };
}

function simplifica(p) {
  const q = [];
  for (const v of p) { if (q.length && q[q.length - 1][0] == v[0] && q[q.length - 1][1] == v[1]) continue; q.push(v) }
  for (let i = q.length - 2; i > 0; i--) { const [a, b, c] = [q[i - 1], q[i], q[i + 1]]; if ((a[0] == b[0] && b[0] == c[0]) || (a[1] == b[1] && b[1] == c[1])) q.splice(i, 1) }
  return q;
}

/* Trazado SVG de una polilínea ortogonal con las esquinas redondeadas. */
function redondea(p, r = 14) {
  let d = `M${p[0][0]} ${p[0][1]}`;
  for (let i = 1; i < p.length - 1; i++) {
    const [x0, y0] = p[i - 1], [x1, y1] = p[i], [x2, y2] = p[i + 1];
    const l1 = Math.hypot(x1 - x0, y1 - y0), l2 = Math.hypot(x2 - x1, y2 - y1), q = Math.min(r, l1 / 2, l2 / 2);
    if (!l1 || !l2) continue;
    d += ` L${(x1 - (x1 - x0) / l1 * q).toFixed(1)} ${(y1 - (y1 - y0) / l1 * q).toFixed(1)} Q${x1} ${y1} ${(x1 + (x2 - x1) / l2 * q).toFixed(1)} ${(y1 + (y2 - y1) / l2 * q).toFixed(1)}`;
  }
  const z = p[p.length - 1];
  return d + ` L${z[0]} ${z[1]}`;
}
