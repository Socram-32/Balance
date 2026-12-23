// Mi Perfil: preferencias guardadas en este navegador, herramientas y estado de los datos.
import {
  h, app, leer, guardar, CLAVES, METODOS, numero, metodoAlertas, cambiarFormato, actualizarDatos, refrescarVivo,
  fechaHora, nombreCasa,
} from '../base.js';
import { encabezadoPantalla, segmentos, campo, tarjeta, tituloSeccion, icono } from '../componentes.js';

export async function pantalla({ raiz }) {
  const e = app.estado;

  const banca = h('input', { type: 'text', inputmode: 'decimal', autocomplete: 'off', placeholder: 'Opcional', value: leer(CLAVES.bankroll) || '',
    oninput: () => {
      guardar(CLAVES.bankroll, banca.value);
      banca.setAttribute('aria-invalid', String(banca.value.trim() !== '' && numero(banca.value) === null));
    } });
  const umbral = h('input', { type: 'text', inputmode: 'decimal', autocomplete: 'off', value: leer(CLAVES.umbralAlertas) || '',
    placeholder: e ? String(+(e.ev_minimo * 100).toFixed(2)) : '',
    oninput: () => {
      const t = umbral.value.trim().replace(',', '.');
      const valido = t === '' || (Number.isFinite(Number(t)) && Number(t) >= 0);
      umbral.setAttribute('aria-invalid', String(!valido));
      if (valido) guardar(CLAVES.umbralAlertas, t);
    } });

  const accion = (texto, fn, clase = 'boton') => {
    const boton = h('button', { type: 'button', class: clase, onclick: async () => {
      // Sin `disabled`: al deshabilitarse, el botón perdería el foco.
      if (boton.getAttribute('aria-disabled') === 'true') return;
      boton.setAttribute('aria-disabled', 'true');
      try { await fn(); } catch { /* el mensaje ya se mostró */ } finally { boton.removeAttribute('aria-disabled'); }
    }, 'data-k': texto }, icono('actualizar'), texto);
    return boton;
  };
  const enlace = (hash, nombre, titulo, detalle) => h('li', null, h('a', { href: hash },
    icono(nombre), h('span', null, h('strong', null, titulo), h('span', { class: 'tenue' }, detalle))));
  const dato = (rotulo, valor) => h('div', null, h('dt', null, rotulo), h('dd', null, valor));

  raiz.append(encabezadoPantalla('Mi Perfil'),
    h('p', { class: 'tenue' }, 'No hay cuenta ni inicio de sesión: tus preferencias se guardan solo en este navegador.'),
    h('div', { class: 'dos-columnas' },
      h('div', null,
        tituloSeccion('Preferencias'),
        tarjeta({ class: 'pf-campos' },
          segmentos('Formato de momios', [['americano', 'Americano'], ['decimal', 'Decimal']], app.formato, cambiarFormato),
          campo('pf-bankroll', 'Tu bankroll (MXN)', banca)),
        tituloSeccion('Alertas'),
        tarjeta({ class: 'pf-campos' },
          campo('pf-umbral', 'Avisar desde un EV de (%)', umbral),
          segmentos('Método de las alertas', Object.entries(METODOS), metodoAlertas(), (v) => guardar(CLAVES.metodoAlertas, v)),
          h('p', { class: 'tenue' }, 'Las alertas solo aparecen dentro de la app, en la campana. No se envían notificaciones ni correos. Los modelos Poisson y ponderado son orientativos y suelen exagerar el valor.'))),
      h('div', null,
        tituloSeccion('Herramientas'),
        h('ul', { class: 'tarjeta pf-enlaces' },
          enlace('#/arbitraje', 'balanza', 'Arbitraje', 'Reparto entre casas'),
          enlace('#/conversor', 'calculadora', 'Conversor de momios', 'Americano, decimal y probabilidad')),
        tituloSeccion('Datos'),
        tarjeta(null,
          e ? h('dl', { class: 'pf-datos' },
            dato('Modo', e.demo ? 'Demo (ficticio)' : 'Datos reales'),
            dato('Última actualización', e.ultima_actualizacion ? fechaHora(e.ultima_actualizacion) : 'Sin actualizar todavía'),
            dato('Consultas restantes', Number.isFinite(e.cuota_restante) ? String(e.cuota_restante) : 'Dato no disponible'),
            dato('Casa de referencia', nombreCasa(e.casa_sharp)),
            dato('Momios vigentes durante', `${e.minutos_vigencia} min`))
            : h('p', { class: 'tenue' }, 'No se pudo leer el estado de los datos.'),
          h('div', { class: 'pf-botones' },
            accion('Actualizar momios', actualizarDatos),
            e?.funciones?.vivo ? accion('Actualizar marcadores', refrescarVivo, 'boton secundario') : null),
          e && !e.demo ? h('p', { class: 'tenue' }, 'Cada actualización gasta consultas de tu cuota.') : null))),
    tituloSeccion('Juego responsable'),
    tarjeta(null,
      h('p', null, h('strong', null, 'Solo para mayores de 18 años.')),
      h('p', { class: 'tenue' }, 'Apostar puede causar adicción. Fija un límite antes de empezar, apuesta solo dinero que puedas perder y no intentes recuperar pérdidas. Si deja de ser un juego, busca ayuda profesional. El EV es una estimación y no garantiza ganancias.')));
}
