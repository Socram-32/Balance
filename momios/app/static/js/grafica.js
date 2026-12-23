/* grafica.js: movimiento de línea.
     graficaLinea(series, vistos={casa: ISO}) -> {el, pintar()}  (series = respuesta de /historial; llamar pintar() ya insertado)
     bloqueMovimiento(evento, mercados) -> {el, elegirMercado(indice), pintar()}
        (mercados = de GET /api/eventos/{id}; incluye selector de selección y pide el historial)
*/
import { h, s, app, api, cargar, vacio, momio, nombreCasa, nombreSeleccion, diaHoraCorta } from './base.js';
import { campo } from './componentes.js';

export function graficaLinea(series, vistos = {}) {
  const caja = h('div', { class: 'grafica tarjeta' });
  const limpias = series.map((x) => ({
    casa: x.casa,
    puntos: x.puntos.map((p) => ({ t: Date.parse(p.t), d: p.decimal }))
      .filter((p) => Number.isFinite(p.t) && p.d > 1).sort((a, b) => a.t - b.t),
  })).filter((x) => x.puntos.length);
  if (!limpias.length) return { el: vacio('Todavía no hay historial para esta selección.'), pintar() {} };
  // El último precio se prolonga solo hasta la última vez que se vio.
  for (const x of limpias) x.fin = Math.max(x.puntos.at(-1).t, Date.parse(vistos[x.casa]) || 0);

  // Máximo tres casas en color; el resto en gris.
  const color = new Map();
  const sharp = limpias.find((x) => x.casa === app.estado?.casa_sharp);
  if (sharp) color.set(sharp.casa, 1);
  const mejor = limpias.filter((x) => x !== sharp).sort((a, b) => b.puntos.at(-1).d - a.puntos.at(-1).d)[0];
  if (mejor) color.set(mejor.casa, sharp ? 2 : 1);

  const leyenda = h('div', { class: 'leyenda', role: 'group', 'aria-label': 'Casas resaltadas (máximo tres)' });
  const lienzo = h('div');
  const globo = h('div', { class: 'globo', hidden: true });
  const tabla = h('div', { class: 'desliza' });
  caja.append(leyenda, lienzo, globo, h('details', null, h('summary', null, 'Ver cambios en tabla'), tabla));

  const alternar = (casa) => {
    if (color.has(casa)) color.delete(casa);
    else {
      const usados = new Set(color.values());
      let libre = [1, 2, 3].find((n) => !usados.has(n));
      if (!libre) { const [primera, n] = color.entries().next().value; color.delete(primera); libre = n; }
      color.set(casa, libre);
    }
    pintar();
    [...leyenda.children].find((b) => b.dataset.casa === casa)?.focus();
  };

  function pintar() {
    globo.hidden = true;
    leyenda.replaceChildren(...limpias.map((x) => {
      const n = color.get(x.casa);
      return h('button', { type: 'button', class: 'pildora', 'data-casa': x.casa, 'aria-pressed': String(Boolean(n)), onclick: () => alternar(x.casa) },
        h('span', { class: `clave ${n ? 'c' + n : ''}`, 'aria-hidden': 'true' }),
        `${nombreCasa(x.casa)} ${momio(x.puntos.at(-1).d)}`);
    }));
    const cambios = limpias.flatMap((x) => x.puntos.map((p) => ({ ...p, casa: x.casa }))).sort((a, b) => b.t - a.t);
    tabla.replaceChildren(h('table', null,
      h('thead', null, h('tr', null, h('th', null, 'Desde'), h('th', null, 'Casa'), h('th', { class: 'num' }, 'Momio'))),
      h('tbody', null, cambios.map((c) => h('tr', null, h('td', null, diaHoraCorta(c.t)), h('td', null, nombreCasa(c.casa)), h('td', { class: 'num' }, momio(c.d)))))));

    const W = Math.max(260, lienzo.clientWidth || 600), H = 240, m = { i: 46, d: 10, a: 10, b: 26 };
    const t0 = Math.min(...limpias.map((x) => x.puntos[0].t));
    let t1 = Math.max(...limpias.map((x) => x.fin));
    if (t1 <= t0) t1 = t0 + 3600e3;
    const ds = cambios.map((c) => c.d);
    let lo = Math.min(...ds), hi = Math.max(...ds);
    const holgura = Math.max((hi - lo) * 0.1, 0.02);
    lo = Math.max(1.001, lo - holgura); hi += holgura;
    const X = (t) => m.i + ((t - t0) / (t1 - t0)) * (W - m.i - m.d);
    const Y = (d) => m.a + (1 - (d - lo) / (hi - lo)) * (H - m.a - m.b);

    // La posición es lineal en decimal; las etiquetas usan el formato activo.
    const svg = s('svg', { viewBox: `0 0 ${W} ${H}`, width: W, height: H, tabindex: '0', role: 'img',
      'aria-label': 'Movimiento del momio por casa. Usa las flechas para recorrer el tiempo; los datos también están en la tabla.' });
    for (let i = 0; i <= 3; i++) {
      const d = lo + ((hi - lo) * i) / 3;
      svg.append(s('line', { class: 'rejilla', x1: m.i, x2: W - m.d, y1: Y(d), y2: Y(d) }),
        s('text', { x: m.i - 6, y: Y(d) + 4, 'text-anchor': 'end' }, momio(d)));
    }
    const nTicks = W < 480 ? 1 : 4;
    for (let i = 0; i <= nTicks; i++) {
      const t = t0 + ((t1 - t0) * i) / nTicks;
      svg.append(s('text', { x: X(t), y: H - 8, 'text-anchor': i === 0 ? 'start' : i === nTicks ? 'end' : 'middle' }, diaHoraCorta(t)));
    }
    // Las casas resaltadas se dibujan al final para quedar encima.
    const orden = [...limpias].sort((a, b) => (color.has(a.casa) ? 1 : 0) - (color.has(b.casa) ? 1 : 0));
    for (const x of orden) {
      const n = color.get(x.casa);
      let d = `M${X(x.puntos[0].t)},${Y(x.puntos[0].d)}`;
      for (const p of x.puntos.slice(1)) d += `H${X(p.t)}V${Y(p.d)}`;
      d += `H${X(x.fin)}`;
      svg.append(s('path', { d, class: `serie ${n ? 's' + n : ''}`, 'data-casa': x.casa }));
      if (n) svg.append(s('circle', { class: `punto s${n}`, cx: X(x.fin), cy: Y(x.puntos.at(-1).d), r: 4 }));
    }
    const cruz = s('line', { class: 'cruz', y1: m.a, y2: H - m.b, visibility: 'hidden' });
    svg.append(cruz);

    const momentos = [...new Set([...cambios.map((c) => c.t), t1])].sort((a, b) => a - b);
    let indice = momentos.length - 1;
    const mostrar = (t) => {
      const x = X(t);
      cruz.setAttribute('x1', x); cruz.setAttribute('x2', x); cruz.setAttribute('visibility', 'visible');
      const filas = limpias.map((serie) => ({ casa: serie.casa, p: t <= serie.fin ? serie.puntos.findLast((p) => p.t <= t) : null }))
        .filter((f) => f.p).sort((a, b) => b.p.d - a.p.d);
      globo.replaceChildren(h('div', null, h('span', { class: 'tenue' }, diaHoraCorta(t))),
        ...filas.map((f) => h('div', null,
          h('span', { class: `clave ${color.has(f.casa) ? 'c' + color.get(f.casa) : ''}` }),
          h('strong', null, momio(f.p.d)), h('span', null, nombreCasa(f.casa)))));
      globo.hidden = false;
      const izquierda = x > W / 2 ? x - globo.offsetWidth - 2 : x + 20;
      globo.style.left = `${Math.max(4, Math.min(izquierda, caja.clientWidth - globo.offsetWidth - 4))}px`;
      globo.style.top = `${lienzo.offsetTop + 8}px`;
    };
    const ocultar = () => { globo.hidden = true; cruz.setAttribute('visibility', 'hidden'); };
    const apuntar = (e) => {
      const r = svg.getBoundingClientRect();
      const px = (e.clientX - r.left) * (W / r.width);
      mostrar(Math.max(t0, Math.min(t1, t0 + ((px - m.i) / (W - m.i - m.d)) * (t1 - t0))));
    };
    svg.addEventListener('pointermove', apuntar);
    svg.addEventListener('pointerdown', apuntar);
    svg.addEventListener('pointerleave', (e) => { if (e.pointerType === 'mouse') ocultar(); });
    svg.addEventListener('focus', () => mostrar(momentos[indice]));
    svg.addEventListener('blur', ocultar);
    svg.addEventListener('keydown', (e) => {
      const paso = { ArrowLeft: -1, ArrowRight: 1 }[e.key];
      if (e.key === 'Escape') ocultar();
      if (!paso) return;
      e.preventDefault();
      indice = Math.max(0, Math.min(momentos.length - 1, indice + paso));
      mostrar(momentos[indice]);
    });
    lienzo.replaceChildren(svg);
  }
  return { el: caja, pintar };
}

export function bloqueMovimiento(evento, mercados) {
  const selector = h('div', { class: 'controles' });
  const zona = h('div');
  let actual = null, indice = 0, seleccion = null;

  const pedir = () => {
    const m = mercados[indice];
    actual = null;
    if (!m) { zona.replaceChildren(vacio('Sin historial.')); return; }
    const q = new URLSearchParams({ mercado: m.mercado, seleccion });
    if (m.linea !== null && m.linea !== undefined) q.set('linea', m.linea);
    cargar(zona, () => api(`/api/eventos/${encodeURIComponent(evento.id)}/historial?${q}`), (r) => {
      actual = graficaLinea(r.series, Object.fromEntries(m.casas.map((c) => [c.casa, c.visto])));
      zona.replaceChildren(actual.el);
      actual.pintar();
    });
  };
  const elegirMercado = (i) => {
    indice = i;
    const m = mercados[i];
    if (!m) { selector.replaceChildren(); pedir(); return; }
    seleccion = m.selecciones[0]?.clave;
    const select = h('select', { onchange: () => { seleccion = select.value; pedir(); } },
      m.selecciones.map((x) => h('option', { value: x.clave }, x.nombre || nombreSeleccion(x.clave, evento, m.linea, m.mercado))));
    selector.replaceChildren(campo('seleccion', 'Selección', select));
    pedir();
  };
  const el = h('div', null, selector, zona);
  elegirMercado(0);
  return { el, elegirMercado, pintar: () => actual?.pintar() };
}
