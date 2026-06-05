# PRD — Sistema de Control de Reclutamiento y Selección

## Problema original
Crear una aplicación para control de reclutamiento y selección con lista de entrevistados, dos teléfonos por persona, lista de clientes con identificación, nombre, periodo de garantía y pago, generación de órdenes de trabajo con número de personas y fecha de inicio, y vinculación de cada entrevistado a órdenes.

## Decisiones de arquitectura
- Backend FastAPI con rutas bajo `/api` y persistencia en MongoDB usando `MONGO_URL` existente.
- Frontend React con navegación por secciones: Panel, Candidatos, Clientes y Órdenes.
- Los documentos usan IDs UUID serializables y consultas MongoDB excluyen `_id` para evitar errores JSON.
- Idioma de interfaz: español.
- Estilo visual: dashboard Swiss/high-contrast con sidebar persistente, tablas claras, badges de estado y formularios en modales.

## Personas usuarias
- Reclutador/a: registra candidatos, teléfonos, estado y asignaciones.
- Coordinador/a operativo/a: crea órdenes de trabajo y vincula candidatos.
- Responsable comercial/administrativo: gestiona clientes, garantía y estado de pago.

## Requisitos principales
- CRUD de candidatos con nombre completo, teléfono 1, teléfono 2 y estado: Entrevistado, Aprobado, Rechazado, Contratado.
- CRUD de clientes con identificación, nombre, periodo de garantía y pago como texto simple.
- CRUD de órdenes de trabajo con cliente, cargo/puesto, número de personas y fecha de inicio.
- Vincular y desvincular candidatos a órdenes; un candidato puede estar vinculado a múltiples órdenes en el tiempo.
- Panel con conteos, vacantes abiertas, candidatos recientes y órdenes recientes.

## Implementado — 2026-06-03
- Backend completo con endpoints para candidatos, clientes, órdenes, dashboard y vinculación candidato↔orden.
- Frontend completo en español con sidebar, panel de control, tablas, modales de creación/edición y acciones de vínculo/desvínculo.
- Validación de estados permitidos y cantidad de personas mayor a cero.
- Corrección de overlay de ResizeObserver que afectaba modales/selects.
- Pruebas: lint Python/JS limpio, backend regression `3 passed`, flujo frontend de crear orden con selector y vincular candidato verificado por Playwright.

## Backlog priorizado
### P0
- Ningún bloqueo crítico pendiente.

### P1
- Filtros/búsqueda por nombre, cliente, estado y fecha.
- Confirmación antes de eliminar registros.
- Exportación a Excel/CSV de candidatos, clientes y órdenes.

### P2
- Historial detallado de cambios por candidato y orden.
- Reportes por cliente, pago, garantía y cumplimiento de vacantes.
- Permisos por usuario si se agrega autenticación en una fase posterior.

## Próximas tareas sugeridas
- Agregar filtros rápidos y búsqueda global.
- Añadir confirmaciones de eliminación para proteger datos.
- Crear reporte de vacantes cubiertas vs. pendientes por cliente.

## Implementado — 2026-06-03 — Filtros, exportación y estados ampliados
- Añadidos filtros y búsqueda en Candidatos, Clientes, Órdenes y Reportes.
- Añadidas confirmaciones antes de eliminar candidatos, clientes y órdenes.
- Añadida exportación CSV para candidatos, clientes, órdenes y reporte consolidado por cliente.
- Añadida página Reportes con órdenes, personas requeridas, candidatos vinculados y vacantes pendientes por cliente.
- Estados de candidato actualizados estrictamente a: SERVICIO MEDICO, PENDIENTE, PROCESO, INDUCCION, GARANTIA, ENTREVISTA, CONTRATADO, RECHAZADO RH, RECHAZADO SM, ABANDONO INDUCCION, APTO, ESPERA.
- Estados anteriores normalizados a los nuevos equivalentes y backend configurado para rechazar estados fuera de la lista solicitada.
- Pruebas: lint Python/JS limpio, regresión backend `5 passed`, verificación externa de status legacy=422 y nuevo=201, frontend validado con Playwright para filtros, reportes, selector de estados y confirmación de eliminación.

## Backlog actualizado
### P0
- Ningún bloqueo crítico pendiente.

### P1
- Agregar filtros por rango de fechas en órdenes y reportes.
- Agregar columnas configurables en exportaciones CSV.

### P2
- Agregar gráficos de avance por cliente y por estado de candidato.

## Implementado — 2026-06-03 — Reclutadores y estadísticas
- Añadido módulo Reclutadores con nombre completo, teléfono, correo y estado activo/inactivo.
- Las órdenes ahora pueden tener múltiples reclutadores asignados y un reclutador principal visible.
- Añadida asignación/desasignación de reclutadores desde Órdenes, incluyendo marcar responsable principal.
- Añadidas estadísticas por reclutador: órdenes asignadas, órdenes como principal, personas requeridas, vacantes cubiertas, vacantes pendientes, contratados y candidatos por estado.
- Añadida exportación CSV de estadísticas de reclutadores desde Reclutadores y Reportes.
- Añadido reporte de reclutadores dentro de Reportes Exportables.
- Pruebas: lint Python/JS limpio, regresión backend `6 passed`, validación frontend de Reclutadores, asignación en Órdenes y panel de Reportes.

## Backlog actualizado
### P0
- Ningún bloqueo crítico pendiente.

### P1
- Filtros por fecha y cliente dentro de estadísticas de reclutadores.
- Gráficas visuales de desempeño por reclutador.

### P2
- Metas mensuales por reclutador y ranking de cumplimiento.
