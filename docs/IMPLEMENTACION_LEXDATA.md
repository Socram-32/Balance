# Implementación inicial: botones funcionales + base de datos legal

Este documento te deja una base lista para conectar la UI del mock con backend y BD.

## 1) Botones que debes conectar primero

### Guardar
- **Acción UI:** click en `Guardar`.
- **Endpoint sugerido:** `POST /api/guardados`.
- **Payload:** `userId`, `articuloId`.
- **Comportamiento esperado:** alternar estado guardado/no guardado en la tarjeta del artículo.

### Comparar versiones
- **Acción UI:** click en `Comparar versiones`.
- **Endpoint sugerido:** `GET /api/leyes/:clave/comparar?articulo=1&v1=AAAA-MM-DD&v2=AAAA-MM-DD`.
- **Comportamiento esperado:** abrir modal con texto anterior vs texto vigente (idealmente con diff visual).

### Ver detalle y contexto (criterios)
- **Acción UI:** click en cada criterio del panel derecho.
- **Endpoint sugerido:** `GET /api/criterios?articuloId=:id`.
- **Comportamiento esperado:** navegar al detalle del criterio con resumen + fuente.

## 2) Modelo de base de datos (incluido)

Se agregó un esquema SQL en `db/schema.sql` con tablas para:
- Leyes (`leyes`)
- Estructura jerárquica de ley (`libros_titulos_capitulos`)
- Artículos versionables (`articulos`)
- Reformas históricas (`reformas`)
- Jurisprudencias/tesis (`criterios_judiciales`)
- Relación artículo-criterio (`articulo_criterio`)

## 3) Datos semilla (incluidos)

Se agregó `db/seed_minimo.sql` con:
- Código Civil Federal (CCF)
- Código Nacional de Procedimientos Civiles y Familiares (CNPCF)
- Artículos de ejemplo + reforma de ejemplo

## 4) Siguiente paso recomendado

1. Crear un servicio de ingestión desde fuentes oficiales (DOF / Diputados).
2. Versionar artículos por fecha de vigencia.
3. Conectar búsqueda full-text por artículo, rubro y criterio.
4. Agregar autenticación para soportar guardados por usuario.
