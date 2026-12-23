/* componentes.js: piezas visuales compartidas. Estilos en /static/estilos.css.

     icono(nombre, {clase?, etiqueta?}) -> SVGElement
        nombres: partidos comparador valor estadisticas perfil marca campana buscar volver chevron
        rayo sube baja externo actualizar calculadora balanza alerta info cerrar check
        futbol americano baloncesto beisbol tenis otro   (= grupoDeporte(clave))
     escudo(nombre, {tam=28, url?}) -> Element   (imagen oficial si url https; si falta o falla, escudo propio
        con iniciales. Decorativo: el nombre va como texto aparte)
     foto(url, {tam=40}) -> Element              (foto de jugador o silueta neutra)
     marca() -> Element                                   (logotipo "OddsPulse")
     encabezadoPantalla(titulo, {volver?: hash, acciones?: Element[]}) -> Element (incluye <h1>)
     tituloSeccion(texto, extra?: Element) -> Element     (<h2> con algo a la derecha)
     pildoras({etiqueta, opciones:[{valor, texto, icono?}], actual, alElegir(valor)}) -> Element
     segmentos(etiqueta, [[valor, texto]], actual, alElegir(valor)) -> Element (con rótulo visible)
     campo(id, etiqueta, control) -> Element
     tarjeta(props|null, ...hijos) -> Element             (div.tarjeta; props como en h, "class" se suma)
     insigniaEV(ev, {minimo=0}?) -> Element|null          (solo si ev > 0 y >= minimo)
     enlaceCasa(clave) -> Element|string                  (enlace si la casa tiene url https)
     botonApostar(clave, {texto='Apostar'}?) -> Element|null   (null sin url: mostrar solo Comparar)
     botonComparar(eventoId) -> Element
     formaVED(['V','E','D',...], etiqueta?) -> Element|null    (null si no hay datos)
     selectorPartido(destino: '#/comparador'|'#/estadisticas') -> Element
        (pide /api/eventos; buscador; cada partido enlaza a `${destino}/${id}`)
     encabezadoPartido(evento, {nivel='h1'}?) -> Element  (escudos, liga, fecha o marcador en vivo)
*/
import {
  h, s, api, cargar, vacio, enVivo, fechaHora, hora, rotuloDia, formatoEV, nombreCasa, urlCasa,
} from './base.js';

// Trazos en una rejilla de 24x24.
const ICONOS = {
  partidos: 'M3 5h18v14H3z M12 5v14 M9.5 12a2.5 2.5 0 1 0 5 0a2.5 2.5 0 1 0-5 0 M3 9h3v6H3 M21 9h-3v6h3',
  comparador: 'M4 8h15 M15 4l4 4-4 4 M20 16H5 M9 12l-4 4 4 4',
  valor: 'M12 3c1 4 6 6 6 11a6 6 0 0 1-12 0c0-2 1-4 2.5-5 0 2 1 3 2 3 0-3 0-6 1.500-9z',
  estadisticas: 'M4 20v-6h4v6 M10 20V9h4v11 M16 20V4h4v16 M2 20h20',
  perfil: 'M8 8a4 4 0 1 0 8 0a4 4 0 1 0-8 0 M4 21c0-4.5 3.500-7 8-7s8 2.500 8 7',
  marca: 'M2 12h3l2-5 3 12 3-16 3 13 2-4h4',
  campana: 'M6 17V11a6 6 0 0 1 12 0v6l2 1H4z M10 21h4',
  buscar: 'M4 11a7 7 0 1 0 14 0a7 7 0 1 0-14 0 M16.500 16.500L21 21',
  volver: 'M15 5l-7 7 7 7',
  chevron: 'M6 9l6 6 6-6',
  rayo: 'M13 2L5 14h6l-1 8 8-12h-6z',
  sube: 'M12 19V5 M6 11l6-6 6 6',
  baja: 'M12 5v14 M6 13l6 6 6-6',
  externo: 'M14 4h6v6 M20 4l-9 9 M18 14v6H4V6h6',
  actualizar: 'M20 11a8 8 0 0 0-14-4L4 9 M4 4v5h5 M4 13a8 8 0 0 0 14 4l2-2 M20 20v-5h-5',
  calculadora: 'M5 3h14v18H5z M8 7h8 M8 12h1 M12 12h1 M16 12h0.500 M8 16h1 M12 16h1 M16 16h0.500',
  balanza: 'M12 3v18 M7 21h10 M5 7h14 M5 7l-3 7h6z M19 7l-3 7h6z',
  alerta: 'M12 3l10 18H2z M12 10v5 M12 18v.5',
  info: 'M3 12a9 9 0 1 0 18 0a9 9 0 1 0-18 0 M12 11v6 M12 7v.5',
  cerrar: 'M6 6l12 12 M18 6L6 18',
  check: 'M4 12l5 5L20 6',
  futbol: 'M3 12a9 9 0 1 0 18 0a9 9 0 1 0-18 0 M12 8l4 3-1.500 4.500h-5L8 11z M12 8V3 M16 11l4.500-2 M14.500 15.500l2.500 4 M9.500 15.500L7 19.500 M8 11L3.500 9',
  americano: 'M4 20C3 11 11 3 20 4c1 9-7 17-16 16z M9 15l6-6 M10 12l2 2 M12 10l2 2',
  baloncesto: 'M3 12a9 9 0 1 0 18 0a9 9 0 1 0-18 0 M3 12h18 M12 3v18 M5.500 5.500c4 3 4 10 0 13 M18.500 5.500c-4 3-4 10 0 13',
  beisbol: 'M3 12a9 9 0 1 0 18 0a9 9 0 1 0-18 0 M6 5.500c3.500 3.500 3.500 9.500 0 13 M18 5.500c-3.500 3.500-3.500 9.500 0 13',
  tenis: 'M3 12a9 9 0 1 0 18 0a9 9 0 1 0-18 0 M4 7c6 1 9 8 6 13 M14 4c-3 5 0 12 6 13',
  otro: 'M3 12a9 9 0 1 0 18 0a9 9 0 1 0-18 0 M8 12h8',
};

export function icono(nombre, { clase = '', etiqueta } = {}) {
  return s('svg', {
    viewBox: '0 0 24 24', class: `icono ${clase}`.trim(), focusable: 'false',
    ...(etiqueta ? { role: 'img', 'aria-label': etiqueta } : { 'aria-hidden': 'true' }),
  }, s('path', { d: ICONOS[nombre] || ICONOS.otro }));
}

// Imágenes originales: enteras, sin recorte ni retoque. El respaldo se ve mientras cargan o si fallan.
const cargadas = new Set();
const fallidas = new Set();
function imagen(url, respaldo, tam, clase) {
  const caja = h('i', { class: `img-caja ${clase}`, 'aria-hidden': 'true', style: `width:${tam}px;height:${tam}px` });
  if (typeof url !== 'string' || !/^https:\/\//i.test(url) || fallidas.has(url)) {
    caja.append(respaldo());
    return caja;
  }
  if (cargadas.has(url)) caja.classList.add('cargada');
  else caja.append(respaldo());
  caja.append(h('img', {
    alt: '', width: tam, height: tam, loading: 'lazy', referrerpolicy: 'no-referrer',
    onload: () => {
      cargadas.add(url);
      caja.classList.add('cargada');
      caja.querySelector('svg')?.remove();
      const credito = document.querySelector('#credito');
      if (credito && /^https:\/\/media(-\d+)?\.api-sports\.io\//i.test(url)) credito.hidden = false;
    },
    onerror: () => {
      fallidas.add(url);
      caja.classList.remove('cargada');
      caja.replaceChildren(respaldo());
    },
    src: url,
  }));
  return caja;
}

const silueta = (tam) => s('svg', { viewBox: '0 0 32 32', width: tam, height: tam, class: 'silueta', focusable: 'false' },
  s('circle', { cx: 16, cy: 11, r: 6 }), s('path', { d: 'M4 30c0-8 5-11 12-11s12 3 12 11z' }));
export const foto = (url, { tam = 40 } = {}) => imagen(url, () => silueta(tam), tam, 'foto');
export const escudo = (nombre, { tam = 28, url } = {}) => imagen(url, () => escudoPropio(nombre, tam), tam, 'escudo-caja');

function escudoPropio(nombre, tam) {
  const texto = String(nombre || '?').trim();
  let n = 0;
  for (const c of texto) n = (n * 31 + c.codePointAt(0)) >>> 0;
  const tono = n % 360;
  const palabras = texto.split(/\s+/).filter((p) => !/^(fc|cf|cd|de|del|la|el|los|las|club)$/i.test(p));
  const iniciales = (palabras.length > 1 ? palabras[0][0] + palabras[1][0] : (palabras[0] || texto).slice(0, 2)).toUpperCase();
  return s('svg', { viewBox: '0 0 32 32', width: tam, height: tam, class: 'escudo', focusable: 'false' },
    s('path', { d: 'M3 3h26v15c0 6-6 10-13 12C9 28 3 24 3 18z', fill: `hsl(${tono} 55% 28%)` }),
    s('path', { d: 'M3 3h26v6H3z', fill: `hsl(${(tono + 40 + ((n >>> 9) % 180)) % 360} 75% 60%)` }),
    s('text', { x: 16, y: 21.5, 'text-anchor': 'middle' }, iniciales));
}

export const marca = () => h('a', { class: 'marca', href: '#/partidos' }, icono('marca'), h('span', null, 'OddsPulse'));

export function encabezadoPantalla(titulo, { volver, acciones } = {}) {
  return h('header', { class: 'encabezado' },
    volver ? h('a', { class: 'boton-icono', href: volver, 'aria-label': 'Volver', 'data-volver': true }, icono('volver')) : null,
    h('h1', null, titulo),
    acciones?.length ? h('div', { class: 'encabezado-acciones' }, acciones) : null);
}
export const tituloSeccion = (texto, extra) => h('div', { class: 'titulo-seccion' }, h('h2', null, texto), extra);

export function pildoras({ etiqueta, opciones, actual, alElegir }) {
  const botones = opciones.map((o) => h('button', {
    type: 'button', class: 'pildora', 'aria-pressed': String(o.valor === actual),
    onclick: (e) => {
      const boton = e.currentTarget;
      botones.forEach((b) => b.setAttribute('aria-pressed', String(b === boton)));
      alElegir(o.valor);
    },
  }, o.icono ? icono(o.icono) : null, o.texto));
  return h('div', { class: 'pildoras', role: 'group', 'aria-label': etiqueta }, botones);
}

export function segmentos(etiqueta, opciones, actual, alElegir) {
  const botones = opciones.map(([v, texto]) => h('button', {
    type: 'button', 'aria-pressed': String(v === actual),
    onclick: (e) => {
      const boton = e.currentTarget;
      botones.forEach((b) => b.setAttribute('aria-pressed', String(b === boton)));
      alElegir(v);
    },
  }, texto));
  return h('div', { class: 'campo' }, h('span', { class: 'etiqueta' }, etiqueta),
    h('div', { class: 'segmentos', role: 'group', 'aria-label': etiqueta }, botones));
}

export function campo(id, etiqueta, control) {
  control.id = id;
  return h('div', { class: 'campo' }, h('label', { for: id }, etiqueta), control);
}

export const tarjeta = (props, ...hijos) =>
  h('div', { ...props, class: `tarjeta ${props?.class || ''}`.trim() }, ...hijos);

export function insigniaEV(ev, { minimo = 0 } = {}) {
  if (!Number.isFinite(ev) || ev <= 0 || ev < minimo) return null;
  return h('span', { class: 'insignia-ev' }, `EV ${formatoEV(ev)}`);
}

const externo = { target: '_blank', rel: 'noopener noreferrer sponsored' };
export function enlaceCasa(clave) {
  const url = urlCasa(clave);
  return url ? h('a', { class: 'enlace-casa', href: url, ...externo }, nombreCasa(clave)) : nombreCasa(clave);
}
export function botonApostar(clave, { texto = 'Apostar' } = {}) {
  const url = urlCasa(clave);
  return url ? h('a', { class: 'boton', href: url, ...externo, 'aria-label': `${texto} en ${nombreCasa(clave)} (abre pestaña nueva)` },
    texto, icono('externo')) : null;
}
export const botonComparar = (eventoId) =>
  h('a', { class: 'boton secundario', href: `#/comparador/${encodeURIComponent(eventoId)}` }, 'Comparar');

export function formaVED(lista, etiqueta = 'Forma reciente, lo más nuevo primero') {
  if (!lista?.length) return null;
  const nombres = { V: 'victoria', E: 'empate', D: 'derrota' };
  return h('ul', { class: 'forma', 'aria-label': etiqueta },
    lista.filter((r) => nombres[r]).map((r) => h('li', { class: `forma-${r}`, title: nombres[r] },
      h('span', { 'aria-hidden': 'true' }, r), h('span', { class: 'oculto' }, nombres[r]))));
}

const sinAcentos = (t) => String(t).normalize('NFD').replace(/\p{M}/gu, '').toLowerCase();

export function selectorPartido(destino) {
  const zona = h('div');
  let eventos = [];
  const buscador = h('input', { type: 'search', class: 'ancho-total', placeholder: 'Buscar equipo o liga', 'aria-label': 'Buscar equipo o liga', oninput: () => pintar() });
  const pintar = () => {
    const q = sinAcentos(buscador.value.trim());
    const lista = eventos.filter((e) => !q || sinAcentos(`${e.local} ${e.visita} ${e.liga}`).includes(q));
    zona.replaceChildren(lista.length
      ? h('ul', { class: 'lista-partidos tarjeta' }, lista.map((e) => h('li', null,
        h('a', { href: `${destino}/${encodeURIComponent(e.id)}` },
          h('span', { class: 'lista-equipos' },
            h('span', null, escudo(e.local, { tam: 22, url: e.escudos?.local }), e.local),
            h('span', null, escudo(e.visita, { tam: 22, url: e.escudos?.visita }), e.visita)),
          h('span', { class: 'lista-meta' },
            enVivo(e) ? h('span', { class: 'en-vivo' }, 'En vivo') : h('span', null, `${rotuloDia(e.inicio)} ${hora(e.inicio)}`),
            h('span', { class: 'tenue' }, e.liga))))))
      : vacio(eventos.length ? 'Ningún partido coincide con la búsqueda.' : 'No hay partidos con momios vigentes.'));
  };
  const caja = h('div', { class: 'selector-partido' }, buscador, zona);
  cargar(zona, () => api('/api/eventos'), (r) => { eventos = r.eventos; pintar(); });
  return caja;
}

export function encabezadoPartido(evento, { nivel = 'h1' } = {}) {
  const m = enVivo(evento) ? evento.marcador : null;
  const equipo = (nombre, url) => h('div', { class: 'ep-equipo' }, escudo(nombre, { tam: 48, url }), h('span', null, nombre));
  return h('div', { class: 'tarjeta encabezado-partido' },
    h(nivel, { class: 'oculto' }, `${evento.local} vs ${evento.visita}`),
    h('p', { class: 'tenue' }, evento.liga),
    h('div', { class: 'ep-fila' }, equipo(evento.local, evento.escudos?.local),
      h('div', { class: 'ep-centro' }, m ? h('strong', null, `${m.local} - ${m.visita}`) : h('strong', null, 'vs')),
      equipo(evento.visita, evento.escudos?.visita)),
    enVivo(evento) && !m
      ? h('p', { class: 'tenue' }, `Partido iniciado, sin marcador · ${fechaHora(evento.inicio)}`)
      : enVivo(evento)
      ? h('p', null, h('span', { class: 'en-vivo' }, m?.minuto ? `En vivo · Min ${m.minuto}` : 'En vivo'),
        m?.visto ? h('span', { class: 'tenue' }, ` visto ${hora(m.visto)}`) : null)
      : h('p', { class: 'tenue' }, fechaHora(evento.inicio)));
}
