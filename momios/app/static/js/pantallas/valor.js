// Apuestas de valor (EV+). Solo partidos que no han empezado.
import {
  h, app, api, cargar, vacio, momio, porcentaje, dinero, numero, leer, guardar, CLAVES, METODOS,
  bankroll, umbralAlertas, metodoAlertas, nombreCasa, nombreMercado, nombreSeleccion,
  rotuloDia, hora, enVivo, grupoDeporte, GRUPOS,
} from '../base.js';
import {
  encabezadoPantalla, segmentos, campo, tarjeta, escudo, insigniaEV, enlaceCasa, botonApostar, botonComparar, icono,
} from '../componentes.js';

// Mientras no se toquen, método y EV mínimo siguen a los de las alertas (Mi Perfil).
const filtros = { metodo: null, evMin: null, deporte: '', liga: '', visibles: 20 };
const POR_PAGINA = 20;
const pct = (fraccion) => +(fraccion * 100).toFixed(2);

export async function pantalla({ raiz, alRedibujar }) {
  const metodo = () => filtros.metodo ?? metodoAlertas();
  const evMin = () => filtros.evMin ?? pct(umbralAlertas());
  const zona = h('div');
  const nota = h('p', { class: 'v-nota', role: 'note' });
  const cuenta = h('p', { class: 'tenue', role: 'status' });
  const historial = h('a', { class: 'rd-enlace' });
  let datos = null;

  const pildora = (id, etiqueta, alCambiar) => {
    const select = h('select', { id, class: 'v-pildora', 'aria-label': etiqueta, onchange: () => { filtros.visibles = POR_PAGINA; alCambiar(select.value); } });
    return select;
  };
  const opciones = (select, lista, actual) => {
    select.replaceChildren(...lista.map(([v, t]) => h('option', { value: v }, t)));
    select.value = actual;
  };
  const liga = pildora('v-liga', 'Liga', (v) => { filtros.liga = v; pintar(); });
  const deporte = pildora('v-deporte', 'Deporte', (v) => { filtros.deporte = v; filtros.liga = ''; pintar(); });
  const minimo = pildora('v-ev', 'EV mínimo', (v) => { filtros.evMin = Number(v); pedir(); });
  const grupos = new Set((app.estado?.deportes || []).map((d) => grupoDeporte(d.clave)));
  opciones(deporte, [['', 'Todos los deportes'], ...Object.entries(GRUPOS).filter(([g]) => grupos.has(g))], filtros.deporte);
  const niveles = [...new Set([0, 1, 2, 3, 5, 10, evMin()])].sort((a, b) => a - b);
  opciones(minimo, niveles.map((n) => [String(n), n === 0 ? 'Cualquier EV+' : `EV ≥ ${n}%`]), String(evMin()));

  const banca = h('input', { type: 'text', inputmode: 'decimal', autocomplete: 'off', placeholder: 'Opcional', value: leer(CLAVES.bankroll) || '',
    oninput: () => {
      guardar(CLAVES.bankroll, banca.value);
      banca.setAttribute('aria-invalid', String(banca.value.trim() !== '' && numero(banca.value) === null));
      pintar();
    } });

  const ficha = (a) => {
    const seleccion = a.seleccion_nombre || nombreSeleccion(a.seleccion, a, a.linea, a.mercado);
    const banco = bankroll();
    return h('article', { class: 'tarjeta v-ficha', tabindex: '-1' },
      h('header', { class: 'v-cabeza' },
        h('span', { class: 'v-escudos' }, escudo(a.local, { tam: 24, url: a.escudos?.local }), escudo(a.visita, { tam: 24, url: a.escudos?.visita })),
        h('h2', null, `${a.local} vs ${a.visita}`),
        insigniaEV(a.ev)),
      h('p', { class: 'tenue' }, `${a.liga} · ${rotuloDia(a.inicio)} ${hora(a.inicio)}`),
      h('div', { class: 'v-datos' },
        h('div', null,
          h('span', { class: 'tenue' }, nombreMercado(a.mercado, a.linea)),
          h('strong', null, seleccion),
          h('span', null, enlaceCasa(a.casa), ' @ ', h('strong', null, momio(a.decimal))),
          a.manual ? h('span', { class: 'tenue' }, 'captura manual') : null),
        h('div', { class: 'v-derecha' },
          h('span', { class: 'tenue' }, 'Estimada vs implícita'),
          h('span', null, h('strong', null, porcentaje(a.p_real)), ` vs ${porcentaje(a.p_implicita)}`),
          h('span', { class: 'tenue' }, 'Monto ¼ Kelly'),
          h('strong', null, banco ? dinero(banco * a.kelly) : `${porcentaje(a.kelly)} del bankroll`))),
      h('div', { class: 'v-acciones' }, botonComparar(a.evento_id), botonApostar(a.casa)));
  };

  const pintar = () => {
    if (!datos) return;
    const porJugar = datos.filter((a) => !enVivo(a) && Date.parse(a.inicio) > Date.now());
    const delDeporte = porJugar.filter((a) => !filtros.deporte || grupoDeporte(a.deporte) === filtros.deporte);
    const ligas = [...new Set(delDeporte.map((a) => a.liga))].sort((a, b) => a.localeCompare(b, 'es'));
    if (!ligas.includes(filtros.liga)) filtros.liga = '';
    opciones(liga, [['', 'Todas las ligas'], ...ligas.map((l) => [l, l])], filtros.liga);
    const lista = delDeporte.filter((a) => !filtros.liga || a.liga === filtros.liga);
    cuenta.textContent = lista.length
      ? `${lista.length} ${lista.length === 1 ? 'apuesta' : 'apuestas'} con valor, de mayor a menor EV.${lista.length > filtros.visibles ? ` Se muestran ${filtros.visibles}.` : ''}`
      : '';
    if (!lista.length) {
      zona.replaceChildren(vacio(porJugar.length
        ? `No hay apuestas con valor${filtros.deporte ? ` en ${GRUPOS[filtros.deporte]}` : ''} con estos filtros.`
        : 'Ninguna apuesta supera ese EV mínimo con este método. Baja el mínimo o prueba otro método.'));
      return;
    }
    const mas = lista.length > filtros.visibles ? h('button', { type: 'button', class: 'boton secundario v-mas', onclick: () => {
      const primera = filtros.visibles;
      filtros.visibles += POR_PAGINA;
      pintar();
      zona.querySelectorAll('.v-ficha')[primera]?.focus();
    } }, 'Ver más') : null;
    zona.replaceChildren(...[h('div', { class: 'v-lista' }, lista.slice(0, filtros.visibles).map(ficha)), mas].filter(Boolean));
  };

  const pedir = () => {
    datos = null;
    cuenta.textContent = '';
    nota.textContent = metodo() === 'sharp'
      ? `Probabilidad estimada: la línea de ${nombreCasa(app.estado?.casa_sharp || 'referencia')} sin comisión. Es una estimación, no una garantía.`
      : 'Modelo orientativo: los modelos suelen exagerar el valor. Solo usa resultados pasados e ignora lesiones, alineaciones y noticias.';
    nota.classList.toggle('aviso', metodo() !== 'sharp');
    historial.href = `#/rendimiento?metodo=${metodo()}`;
    historial.replaceChildren(icono('estadisticas'), metodo() === 'sharp'
      ? '¿Han sido buenas estas apuestas? Ver rendimiento' : `Ver cómo le ha ido al método ${METODOS[metodo()]}`);
    const q = new URLSearchParams({ metodo: metodo(), ev_min: String(evMin() / 100) });
    cargar(zona, () => api(`/api/valor?${q}`), (r) => { datos = r.apuestas; pintar(); });
  };

  raiz.append(encabezadoPantalla('Value Bets'),
    h('div', { class: 'v-filtros' }, liga, deporte, minimo),
    h('div', { class: 'controles' },
      segmentos('Método', Object.entries(METODOS), metodo(), (v) => { filtros.metodo = v; filtros.visibles = POR_PAGINA; pedir(); }),
      campo('v-bankroll', 'Tu bankroll (MXN)', banca)),
    nota, h('p', null, historial), cuenta, zona,
    tarjeta({ class: 'tenue' }, 'El monto es ¼ del criterio de Kelly. El bankroll solo se guarda en este navegador. Los partidos en juego no aparecen aquí.'));
  alRedibujar(pintar);
  pedir();
}
