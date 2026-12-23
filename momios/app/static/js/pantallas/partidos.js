// Partidos: en vivo, destacados, ligas y la lista de próximos.
import {
  h, app, api, cargar, vacio, momio, hora, dia, claveDia, rotuloDia, cuentaRegresiva, nombreCasa, enVivo,
  tieneEmpate, grupoDeporte, GRUPOS, umbralAlertas, alertasNuevas, refrescarVivo,
} from '../base.js';
import { icono, escudo, marca, pildoras, tituloSeccion, insigniaEV } from '../componentes.js';

const PASO = 20;
// Los filtros sobreviven al ir al comparador y volver.
const filtro = { deporte: '', liga: '', dia: 'todos', texto: '', buscando: false, visibles: PASO };
const plegadas = new Set();

const sinAcentos = (t) => String(t).normalize('NFD').replace(/\p{M}/gu, '').toLowerCase();
const enlace = (ev) => `#/comparador/${encodeURIComponent(ev.id)}`;
const claves = (ev) => (tieneEmpate(ev) ? ['local', 'empate', 'visita'] : ['local', 'visita']);
const ROTULO = { local: '1', empate: 'X', visita: '2' };
const LARGO = { local: 'Local', empate: 'Empate', visita: 'Visita' };
const marcaEV = (ev) => insigniaEV(ev.mejor_ev, { minimo: umbralAlertas() });

function tarjetaVivo(ev) {
  const m = ev.marcador;
  const equipo = (lado) => h('span', { class: 'vivo-equipo' }, escudo(ev[lado], { tam: 40, url: ev.escudos?.[lado] }), h('span', null, ev[lado]));
  return h('a', { class: 'vivo-tarjeta', href: enlace(ev), 'data-k': `v${ev.id}` },
    h('span', { class: 'en-vivo' }, m.minuto ? `En vivo · Min ${m.minuto}` : 'En vivo'),
    h('span', { class: 'vivo-fila' }, equipo('local'),
      h('strong', { class: 'vivo-marcador' }, `${m.local} - ${m.visita}`),
      equipo('visita')),
    h('span', { class: 'vivo-pie' }, m.visto ? `${ev.liga} · visto ${hora(m.visto)}` : ev.liga));
}

function tarjetaDestacada(ev) {
  return h('a', { class: 'destacado', href: enlace(ev), 'data-k': `d${ev.id}` },
    h('span', { class: 'destacado-liga' }, ev.liga),
    h('span', { class: 'destacado-escudos' }, escudo(ev.local, { tam: 34, url: ev.escudos?.local }), h('span', { 'aria-hidden': 'true' }, 'VS'), escudo(ev.visita, { tam: 34, url: ev.escudos?.visita })),
    h('span', { class: 'destacado-nombres' }, h('span', null, ev.local), h('span', { class: 'oculto' }, ' contra '), h('span', null, ev.visita)),
    h('span', { class: 'destacado-hora' }, cuentaRegresiva(ev.inicio) || `${rotuloDia(ev.inicio)} ${hora(ev.inicio)}`),
    h('span', { class: 'destacado-momios' }, claves(ev).map((k) => {
      const m = ev.mejores?.[k];
      return h('span', null,
        h('span', { class: 'destacado-casa' }, `${ROTULO[k]} · ${m ? nombreCasa(m.casa) : 'sin momio'}`),
        h('strong', null, m ? momio(m.decimal) : '—'));
    })),
    h('span', { class: 'destacado-ev' }, marcaEV(ev)));
}

function fila(ev) {
  const cuenta = cuentaRegresiva(ev.inicio);
  const equipo = (lado) => h('span', { class: 'fila-equipo', title: ev[lado] }, escudo(ev[lado], { tam: 18, url: ev.escudos?.[lado] }), h('span', null, ev[lado]));
  const otros = Number.isFinite(ev.mercados) ? ev.mercados - 1 : 0;
  return h('a', { class: 'fila', href: enlace(ev), 'data-k': `p${ev.id}` },
    h('span', { class: 'fila-meta' },
      h('span', { class: cuenta ? 'fila-hora pronto' : 'fila-hora' }, cuenta || hora(ev.inicio)),
      marcaEV(ev),
      otros > 0 ? h('span', { class: 'fila-mas' }, `+${otros} ${otros === 1 ? 'mercado' : 'mercados'}`) : null),
    h('span', { class: 'fila-equipos' }, equipo('local'), h('span', { class: 'oculto' }, ' contra '), equipo('visita')),
    h('span', { class: 'fila-momios' }, claves(ev).map((k) => {
      const m = ev.mejores?.[k];
      return h('span', { class: m ? 'celda' : 'celda sin' },
        h('span', { class: 'oculto' }, `${LARGO[k]}: `),
        h('span', { class: 'celda-rotulo', 'aria-hidden': 'true' }, ROTULO[k]),
        h('strong', null, m ? momio(m.decimal) : '—'),
        h('span', { class: 'celda-casa' }, m ? nombreCasa(m.casa) : 'sin momio'));
    })));
}

export async function pantalla({ raiz, vigente, alRedibujar }) {
  let eventos = null;
  let firma = '';
  const cuerpo = h('div');

  const contador = h('span', { class: 'campana-cuenta', hidden: true });
  const campana = h('a', { class: 'boton-icono campana', href: '#/valor', 'aria-label': 'Value Bets' }, icono('campana'), contador);
  alertasNuevas().then((n) => {
    if (!vigente() || !n) return;
    contador.textContent = n > 99 ? '99+' : String(n);
    contador.hidden = false;
    campana.setAttribute('aria-label', `Value Bets: ${n} ${n === 1 ? 'nueva' : 'nuevas'}`);
  }).catch(() => { /* sin contador */ });

  const buscador = h('input', { type: 'search', class: 'ancho-total buscador', placeholder: 'Buscar equipo o liga', 'aria-label': 'Buscar equipo o liga', value: filtro.texto, hidden: !filtro.buscando,
    oninput: () => { filtro.texto = buscador.value; filtro.visibles = PASO; pintar(); } });
  const lupa = h('button', { type: 'button', class: 'boton-icono', 'aria-label': 'Buscar', 'aria-expanded': String(filtro.buscando), onclick: () => {
    filtro.buscando = !filtro.buscando;
    lupa.setAttribute('aria-expanded', String(filtro.buscando));
    buscador.hidden = !filtro.buscando;
    if (filtro.buscando) buscador.focus();
    else { filtro.texto = buscador.value = ''; pintar(); }
  } }, icono('buscar'));

  // Se repinta sin perder el foco ni la posición de los carruseles.
  function pintar() {
    if (!eventos) return;
    const foco = cuerpo.contains(document.activeElement) ? document.activeElement.getAttribute('data-k') : null;
    const desplazado = [...cuerpo.querySelectorAll('[data-pos]')].map((el) => [el.dataset.pos, el.scrollLeft]);
    cuerpo.replaceChildren(...secciones().filter(Boolean));
    for (const [pos, x] of desplazado) {
      const el = cuerpo.querySelector(`[data-pos="${pos}"]`);
      if (el) el.scrollLeft = x;
    }
    if (foco) cuerpo.querySelector(`[data-k="${CSS.escape(foco)}"]`)?.focus({ preventScroll: true });
    firma = estadoReloj();
  }

  function verMas() {
    const filas = () => [...cuerpo.querySelectorAll('.fila')];
    const antes = new Set(filas().map((f) => f.dataset.k));
    filtro.visibles += PASO;
    pintar();
    if (!cuerpo.querySelector('.ver-mas')) filas().find((f) => !antes.has(f.dataset.k))?.focus();
  }

  const porJugar = () => eventos.filter((e) => !enVivo(e) && Date.parse(e.inicio) > Date.now());
  // Cambia cuando cambia el día, una cuenta regresiva o empieza un partido.
  const estadoReloj = () => claveDia(Date.now()) + porJugar().map((e) => cuentaRegresiva(e.inicio) || '').join('|') + porJugar().length;

  const grupoPildoras = (nombre, etiqueta, opciones, actual, alElegir) => {
    const el = pildoras({ etiqueta, opciones, actual, alElegir: (v) => {
      alElegir(v);
      filtro.visibles = PASO;
      pintar();
      cuerpo.querySelector(`[data-pos="${nombre}"] [aria-pressed="true"]`)?.focus({ preventScroll: true });
    } });
    el.dataset.pos = nombre;
    [...el.children].forEach((b, i) => { b.dataset.k = `${nombre}:${opciones[i].valor}`; });
    return el;
  };

  function secciones() {
    if (!eventos.length) return [vacio('No hay partidos con momios vigentes. Actualiza los datos desde Mi Perfil.')];
    const grupos = [...new Set(eventos.map((e) => grupoDeporte(e.deporte)))];
    if (filtro.deporte && !grupos.includes(filtro.deporte)) filtro.deporte = '';
    const delDeporte = eventos.filter((e) => !filtro.deporte || grupoDeporte(e.deporte) === filtro.deporte);
    const ligas = [...new Set(delDeporte.map((e) => e.liga))];
    if (filtro.liga && !ligas.includes(filtro.liga)) filtro.liga = '';
    const q = sinAcentos(filtro.texto.trim());
    const pasa = (e) => (!filtro.liga || e.liga === filtro.liga) && (!q || sinAcentos(`${e.local} ${e.visita} ${e.liga}`).includes(q));
    const lista = delDeporte.filter(pasa);
    const vivos = lista.filter((e) => enVivo(e) && e.marcador);
    const proximos = lista.filter((e) => !enVivo(e) && Date.parse(e.inicio) > Date.now())
      .sort((a, b) => Date.parse(a.inicio) - Date.parse(b.inicio));

    const conValor = (e) => (marcaEV(e) ? e.mejor_ev : 0);
    const destacados = q ? [] : [...proximos].sort((a, b) => conValor(b) - conValor(a) || Date.parse(a.inicio) - Date.parse(b.inicio)).slice(0, 6);

    return [
      grupoPildoras('deporte', 'Deporte', [{ valor: '', texto: 'Todos' },
        ...Object.keys(GRUPOS).filter((g) => grupos.includes(g)).map((g) => ({ valor: g, texto: GRUPOS[g], icono: g }))],
      filtro.deporte, (v) => { filtro.deporte = v; filtro.liga = ''; }),
      vivos.length ? h('section', null,
        tituloSeccion('En vivo', app.estado?.funciones?.vivo ? h('button', { type: 'button', class: 'enlace-boton', 'data-k': 'refrescar', onclick: async (e) => {
          // Sin `disabled`: al deshabilitarse, el botón perdería el foco.
          const boton = e.currentTarget;
          if (boton.getAttribute('aria-disabled') === 'true') return;
          boton.setAttribute('aria-disabled', 'true');
          try { await refrescarVivo(); } catch { boton.removeAttribute('aria-disabled'); }
        } }, icono('actualizar'), 'Actualizar') : null),
        h('div', { class: 'carrusel', 'data-pos': 'vivo' }, vivos.map(tarjetaVivo))) : null,
      destacados.length ? h('section', null, tituloSeccion('Destacados'),
        h('div', { class: 'carrusel destacados', 'data-pos': 'destacados' }, destacados.map(tarjetaDestacada))) : null,
      ligas.length > 1 ? h('section', null, tituloSeccion('Ligas'),
        grupoPildoras('liga', 'Liga', [{ valor: '', texto: 'Todas' }, ...ligas.map((l) => ({ valor: l, texto: l }))],
          filtro.liga, (v) => { filtro.liga = v; })) : null,
      seccionProximos(proximos),
    ];
  }

  function seccionProximos(proximos) {
    const hoy = claveDia(Date.now());
    const manana = new Date();
    manana.setDate(manana.getDate() + 1);
    const fijos = { hoy, manana: claveDia(manana) };
    const fechas = new Map(proximos.map((e) => [claveDia(e.inicio), e.inicio]));
    if (filtro.dia === hoy) filtro.dia = 'hoy';
    if (filtro.dia === fijos.manana) filtro.dia = 'manana';
    if (!['todos', 'hoy', 'manana'].includes(filtro.dia) && !fechas.has(filtro.dia)) filtro.dia = 'todos';
    const clave = fijos[filtro.dia] || filtro.dia;
    const elegidos = filtro.dia === 'todos' ? proximos : proximos.filter((e) => claveDia(e.inicio) === clave);

    // día -> liga -> partidos, en orden cronológico
    const dias = new Map();
    for (const e of elegidos) {
      const d = claveDia(e.inicio);
      if (!dias.has(d)) dias.set(d, new Map());
      if (!dias.get(d).has(e.liga)) dias.get(d).set(e.liga, []);
      dias.get(d).get(e.liga).push(e);
    }
    let quedan = filtro.visibles;
    let ocultos = 0;
    const bloques = [];
    for (const [d, porLiga] of dias) {
      const ligas = [];
      for (const [liga, partidos] of porLiga) {
        const k = `${d}|${liga}`;
        const abierta = !plegadas.has(k);
        const mostrar = abierta ? partidos.slice(0, quedan) : [];
        if (abierta) { ocultos += partidos.length - mostrar.length; quedan -= mostrar.length; }
        if (abierta && !mostrar.length) continue;
        ligas.push(h('div', { class: 'liga' },
          h('button', { type: 'button', class: 'liga-titulo', 'data-k': k, 'aria-expanded': String(abierta),
            onclick: () => { if (!plegadas.delete(k)) plegadas.add(k); pintar(); } },
          h('span', null, liga), h('span', { class: 'liga-cuenta' }, String(partidos.length)), icono('chevron')),
          mostrar.map(fila)));
      }
      if (!ligas.length) continue;
      const inicio = [...porLiga.values()][0][0].inicio;
      const rotulo = rotuloDia(inicio);
      bloques.push(h('div', { class: 'dia' },
        h('h3', null, rotulo === 'Hoy' || rotulo === 'Mañana' ? `${rotulo} · ${dia(inicio)}` : dia(inicio)),
        ligas));
    }

    let sinNada = 'No hay partidos por jugarse con estos filtros.';
    if (filtro.texto.trim()) sinNada = `Ningún partido coincide con «${filtro.texto.trim()}».`;
    else if (filtro.dia === 'hoy') sinNada = 'No hay más partidos por jugarse hoy.';
    else if (filtro.dia === 'manana') sinNada = 'No hay partidos para mañana.';

    return h('section', { class: 'proximos' }, tituloSeccion('Próximos'),
      grupoPildoras('dia', 'Día', [{ valor: 'todos', texto: 'Todos' }, { valor: 'hoy', texto: 'Hoy' }, { valor: 'manana', texto: 'Mañana' },
        ...[...fechas].filter(([d]) => d !== hoy && d !== fijos.manana).map(([d, t]) => ({ valor: d, texto: rotuloDia(t) }))],
      filtro.dia, (v) => { filtro.dia = v; }),
      bloques.length ? bloques : vacio(sinNada),
      ocultos > 0 ? h('button', { type: 'button', class: 'boton secundario ver-mas', 'data-k': 'mas',
        onclick: verMas }, `Ver más (${ocultos})`) : null);
  }

  raiz.append(h('header', { class: 'encabezado portada' }, marca(), h('h1', null, 'Partidos'),
    h('div', { class: 'encabezado-acciones' }, campana, lupa)), buscador, cuerpo);
  alRedibujar(pintar);
  const reloj = setInterval(() => {
    if (!vigente()) clearInterval(reloj);
    else if (eventos && estadoReloj() !== firma) pintar();
  }, 15000);
  cargar(cuerpo, () => api('/api/eventos'), (r) => { eventos = r.eventos; pintar(); });
}
