/**
 * Ejemplo de handlers para conectar botones del frontend con backend.
 * Si usas Express: app.use('/api', router)
 */
const express = require('express');
const router = express.Router();

router.post('/guardados', async (req, res) => {
  // body esperado: { userId, articuloId }
  // TODO: insertar en tabla user_guardados
  return res.status(201).json({ ok: true, message: 'Artículo guardado' });
});

router.get('/leyes/:clave/comparar', async (req, res) => {
  // query esperado: ?articulo=1&v1=2024-05-21&v2=2018-06-15
  // TODO: traer 2 versiones del artículo y regresar diff
  return res.json({ ok: true, diff: [] });
});

router.get('/criterios', async (req, res) => {
  // query esperado: ?articuloId=1
  // TODO: join articulo_criterio + criterios_judiciales
  return res.json({ ok: true, data: [] });
});

module.exports = router;
