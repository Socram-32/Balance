// Mi Perfil: preferencias guardadas en este navegador, herramientas y estado de los datos.
import {
  h, app, leer, guardar, CLAVES, METODOS, numero, metodoAlertas, cambiarFormato, actualizarDatos, refrescarVivo,
  fechaHora, nombreCasa, porcentaje, publicar,
} from '../base.js';
import { encabezadoPantalla, segmentos, campo, tarjeta, tituloSeccion, icono } from '../componentes.js';

// Estado, prueba y pasos de Telegram. El token se escribe en .env, nunca en esta pantalla.
function telegram(e) {
  const a = e?.alertas;
  if (!a) return tarjeta(null, h('p', { class: 'tenue' }, 'No se pudo leer el estado de Telegram.'));
  const respuesta = h('p', { class: 'tg-respuesta', role: 'status' });
  const boton = h('button', { type: 'button', class: 'boton', onclick: async () => {
    if (boton.getAttribute('aria-disabled') === 'true') return;
    boton.setAttribute('aria-disabled', 'true');
    respuesta.className = 'tg-respuesta';
    respuesta.textContent = 'Enviando…';
    try {
      await publicar('/api/alertas/prueba', {});
      respuesta.textContent = 'Prueba enviada. Revisa tu Telegram.';
    } catch (err) {
      respuesta.className = 'tg-respuesta error-texto';
      respuesta.textContent = {
        404: 'Telegram no está configurado. Sigue los pasos y reinicia la app.',
        429: 'Acabas de enviar una prueba. Espera 30 segundos e inténtalo otra vez.',
        502: 'Telegram no confirmó el envío. Revisa el token, el chat y tu conexión.',
      }[err.codigo] || err.message;
    } finally { boton.removeAttribute('aria-disabled'); }
  } }, 'Enviar prueba');
  return tarjeta({ class: 'pf-campos tg-bloque' },
    h('p', { class: `tg-estado ${a.telegram ? 'activo' : 'apagado'}` },
      icono(a.telegram ? 'check' : 'alerta'), a.telegram ? 'Telegram activado' : 'Telegram apagado'),
    h('p', { class: 'tenue' }, `Avisa apuestas con EV desde ${porcentaje(a.ev_min)}, solo con el método Línea sharp. Este umbral se cambia en .env (ALERTA_EV_MIN).`),
    a.telegram ? h('p', { class: 'tenue' }, a.ultima ? `Último aviso: ${fechaHora(a.ultima)}` : 'Todavía no se ha enviado ningún aviso de apuestas.') : null,
    e.demo ? h('p', { class: 'tenue' }, 'En demo no se envían avisos de apuestas; solo la prueba.') : null,
    a.telegram ? boton : null,
    respuesta,
    h('details', null, h('summary', null, a.telegram ? 'Cómo se configura' : 'Cómo activarlo'),
      h('ol', null,
        h('li', null, 'En Telegram escribe a @BotFather, envía /newbot y copia el token que te da.'),
        h('li', null, 'Envía un mensaje cualquiera a tu bot nuevo.'),
        h('li', null, 'Abre ', h('code', null, 'https://api.telegram.org/bot<TOKEN>/getUpdates'), ' con tu token y copia el número de chat.id.'),
        h('li', null, 'En el archivo ', h('code', null, '.env'), ' escribe ', h('code', null, 'TELEGRAM_TOKEN'), ' y ', h('code', null, 'TELEGRAM_CHAT_ID'), '.'),
        h('li', null, 'Reinicia la app y pulsa «Enviar prueba». No compartas tu token.'))));
}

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
        tituloSeccion('Alertas en la app'),
        tarjeta({ class: 'pf-campos' },
          campo('pf-umbral', 'Avisar desde un EV de (%)', umbral),
          segmentos('Método de las alertas', Object.entries(METODOS), metodoAlertas(), (v) => guardar(CLAVES.metodoAlertas, v)),
          h('p', { class: 'tenue' }, 'Estas alertas aparecen dentro de la app, en la campana. Para recibir avisos fuera de la app, usa Telegram. Los modelos Poisson y ponderado son orientativos y suelen exagerar el valor.')),
        tituloSeccion('Avisos por Telegram'),
        telegram(e)),
      h('div', null,
        tituloSeccion('Herramientas'),
        h('ul', { class: 'tarjeta pf-enlaces' },
          enlace('#/rendimiento', 'estadisticas', 'Rendimiento', 'Cómo les ha ido a las apuestas marcadas'),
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
