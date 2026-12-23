// Estadísticas de un partido: probabilidad, forma, promedios, enfrentamientos, bajas y línea.
import {
  h, s, app, api, cargar, porcentaje, enVivo, tieneEmpate, grupoDeporte, nombreCasa,
} from '../base.js';
import { encabezadoPantalla, encabezadoPartido, selectorPartido, formaVED, escudo, foto } from '../componentes.js';
import { bloqueMovimiento } from '../grafica.js';

const sinDato = (texto = 'Dato no disponible para este partido.') => h('p', { class: 'est-falta' }, texto);
const seccion = (titulo, ...hijos) => h('section', { class: 'tarjeta est-seccion' }, h('h2', null, titulo), ...hijos);
const equipo = (ev, lado) => h('span', { class: 'est-equipo' }, escudo(ev[lado], { tam: 22, url: ev.escudos?.[lado] }), h('span', null, ev[lado]));
const iniciado = (ev) => enVivo(ev) || Date.parse(ev.inicio) <= Date.now();

function rotuloFuente(fuente) {
  if (fuente === 'sharp') return `Fuente: línea sharp (${nombreCasa(app.estado?.casa_sharp || 'referencia')}) sin comisión.`;
  return `Fuente: modelo ${fuente === 'poisson' ? 'Poisson' : 'ponderado'}, orientativo (solo resultados pasados).`;
}

// Medio anillo: local, empate y visita de izquierda a derecha, con un hueco entre tramos.
function medidor(partes) {
  const R = 80, C = 100, total = partes.reduce((n, p) => n + p.p, 0) || 1;
  const punto = (a) => `${(C + R * Math.cos(a)).toFixed(2)},${(C - R * Math.sin(a)).toFixed(2)}`;
  const hueco = 2.5 / R;
  let desde = Math.PI;
  const arcos = partes.map((p, i) => {
    const hasta = desde - (p.p / total) * Math.PI;
    const a = desde - (i ? hueco / 2 : 0), b = hasta + (i < partes.length - 1 ? hueco / 2 : 0);
    desde = hasta;
    return a > b ? s('path', { class: `est-arco est-${p.clave}`, d: `M${punto(a)}A${R},${R} 0 0 1 ${punto(b)}` },
      s('title', null, `${p.rotulo}: ${porcentaje(p.p)}`)) : null;
  });
  const favorito = partes.reduce((m, p) => (p.p > m.p ? p : m));
  return s('svg', { viewBox: '0 0 200 112', class: 'est-medidor', role: 'img',
    'aria-label': `Probabilidad: ${partes.map((p) => `${p.rotulo} ${porcentaje(p.p)}`).join(', ')}` },
  arcos,
  s('text', { x: 100, y: 84, class: 'est-cifra' }, porcentaje(favorito.p)),
  s('text', { x: 100, y: 102, class: 'est-rotulo' }, { local: 'Local', empate: 'Empate', visita: 'Visita' }[favorito.clave]));
}

function probabilidad(ev, p) {
  const titulo = 'Probabilidad de ganar';
  if (!p) return seccion(titulo, sinDato());
  const partes = [
    { clave: 'local', rotulo: ev.local, p: p.local },
    { clave: 'empate', rotulo: 'Empate', p: p.empate },
    { clave: 'visita', rotulo: ev.visita, p: p.visita },
  ].filter((x) => Number.isFinite(x.p));
  return seccion(titulo, medidor(partes),
    h('ul', { class: `est-leyenda est-n${partes.length}` }, partes.map((x) => h('li', null,
      h('span', { class: `est-clave est-${x.clave}`, 'aria-hidden': 'true' }),
      h('span', { class: 'est-nombre' }, x.rotulo),
      h('strong', null, porcentaje(x.p))))),
    h('p', { class: 'tenue' }, `${rotuloFuente(p.fuente)}${iniciado(ev) ? ' Calculada antes del partido.' : ''}`));
}

function forma(ev, f) {
  const titulo = 'Forma reciente';
  if (!f) return seccion(titulo, sinDato());
  return seccion(titulo,
    ['local', 'visita'].map((l) => h('div', { class: 'est-fila' }, equipo(ev, l),
      formaVED(f[l], `Forma de ${ev[l]}, lo más nuevo primero`) || sinDato('Dato no disponible.'))),
    h('p', { class: 'tenue' }, 'V victoria, E empate, D derrota. El más reciente primero.'));
}

const unidad = (deporte) => ({ futbol: 'Goles', beisbol: 'Carreras', baloncesto: 'Puntos', americano: 'Puntos', tenis: 'Sets' }[grupoDeporte(deporte)] || 'Tantos');

function promedios(ev, g) {
  const titulo = `${unidad(ev.deporte)} por partido`;
  if (!g) return seccion(titulo, sinDato());
  const celda = (v) => h('td', { class: 'num' }, Number.isFinite(v) ? v.toFixed(1) : '—');
  return seccion(titulo, h('table', { class: 'est-tabla' },
    h('thead', null, h('tr', null, ['Equipo', 'A favor', 'En contra', 'Partidos'].map((t, i) =>
      h('th', { scope: 'col', class: i ? 'num' : '' }, t)))),
    h('tbody', null, ['local', 'visita'].map((l) => h('tr', null,
      h('th', { scope: 'row' }, equipo(ev, l)), celda(g[l]?.a_favor), celda(g[l]?.en_contra),
      h('td', { class: 'num' }, g[l]?.partidos ?? '—'))))));
}

function directos(ev, d) {
  const titulo = 'Enfrentamientos directos';
  if (!d) return seccion(titulo, sinDato());
  if (!d.partidos) return seccion(titulo, sinDato('Sin enfrentamientos directos en el historial.'));
  const cifra = (n, rotulo) => h('li', null, h('strong', null, n), h('span', null, rotulo));
  return seccion(titulo,
    h('ul', { class: 'est-cuenta' },
      cifra(d.local, `Ganó ${ev.local}`),
      tieneEmpate(ev) || d.empate ? cifra(d.empate, 'Empates') : null,
      cifra(d.visita, `Ganó ${ev.visita}`)),
    h('p', { class: 'tenue' }, `${d.partidos} ${d.partidos === 1 ? 'partido registrado' : 'partidos registrados'}.`),
    h('ul', { class: 'est-lista' }, (d.ultimos || []).map((u) => h('li', null,
      h('span', { class: 'tenue' }, new Date(u.fecha).toLocaleDateString('es-MX', { day: 'numeric', month: 'short', year: 'numeric' })),
      h('span', null, u.local, ' ', h('strong', null, `${u.goles_local}-${u.goles_visita}`), ' ', u.visita)))));
}

function bajas(ev, l) {
  const titulo = 'Lesiones y bajas';
  if (!l) return seccion(titulo, sinDato('Dato de lesiones no disponible para este partido.'));
  return seccion(titulo, ['local', 'visita'].map((lado) => h('div', { class: 'est-bajas' }, equipo(ev, lado),
    l[lado]?.length
      ? h('ul', { class: 'est-lista' }, l[lado].map((b) => h('li', { class: 'est-baja' }, foto(b.foto),
        h('span', null, h('strong', null, b.jugador), h('span', { class: 'tenue' }, b.motivo)))))
      : h('p', { class: 'tenue' }, l[lado] ? 'Sin bajas reportadas' : 'Dato no disponible'))));
}

function marcadorProbable(ev, m) {
  const titulo = 'Marcador más probable';
  if (!m) {
    return seccion(titulo, sinDato(grupoDeporte(ev.deporte) === 'futbol'
      ? 'Dato no disponible: faltan resultados para calcularlo.'
      : 'No disponible: solo se calcula para fútbol.'));
  }
  return seccion(titulo,
    h('p', { class: 'est-marcador' },
      h('strong', null, `${m.local}-${m.visita} · ${porcentaje(m.p, m.p < 0.01 ? 1 : 0)}`),
      h('span', { class: 'est-etiqueta' }, 'orientativo')),
    h('p', { class: 'tenue' }, `Goles de ${ev.local} primero. Modelo Poisson con resultados pasados${iniciado(ev) ? ', calculado antes del partido' : ''}; aun el marcador más probable suele fallar.`));
}

export async function pantalla({ raiz, id, alRedibujar }) {
  if (!id) {
    raiz.append(encabezadoPantalla('Estadísticas'), selectorPartido('#/estadisticas'));
    return;
  }
  const zona = h('div');
  raiz.append(encabezadoPantalla('Estadísticas', { volver: '#/estadisticas' }), zona);
  const ruta = `/api/eventos/${encodeURIComponent(id)}`;
  let movimiento = null;
  alRedibujar(() => movimiento?.pintar());
  cargar(zona, () => Promise.all([api(ruta), api(`${ruta}/estadisticas`)]), ([{ evento: ev, mercados }, e]) => {
    document.title = `${ev.local} vs ${ev.visita} · OddsPulse`;
    // Ya iniciado no se muestran momios: son previos al partido.
    movimiento = iniciado(ev) ? null : bloqueMovimiento(ev, mercados);
    zona.replaceChildren(...[
      encabezadoPartido(ev, { nivel: 'h2' }),
      iniciado(ev) && !ev.marcador ? h('p', { class: 'estado' }, 'Partido iniciado, sin marcador') : null,
      h('p', { class: 'est-enlace' }, h('a', { href: `#/comparador/${encodeURIComponent(ev.id)}` }, 'Comparar momios de este partido')),
      h('div', { class: 'dos-columnas' },
        h('div', null, probabilidad(ev, e.probabilidades), forma(ev, e.forma), promedios(ev, e.goles)),
        h('div', null, directos(ev, e.h2h), bajas(ev, e.lesiones), marcadorProbable(ev, e.marcador_probable))),
      h('h2', null, 'Movimiento de línea'),
      movimiento ? movimiento.el : sinDato('Partido iniciado: no se muestran momios.'),
    ].filter(Boolean));
    movimiento?.pintar();
  });
}
