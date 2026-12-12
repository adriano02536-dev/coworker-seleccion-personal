---
name: postular
description: Envío asistido de postulaciones con Claude in Chrome a partir de la cola del Coworker. Doble check humano - `coworker ok` en la terminal y un "sí" en el chat con el formulario ya lleno. Úsala con /postular [id1,id2] o cuando el usuario diga "envía las aprobadas" o "postula la cola".
---

# /postular — Envío asistido con doble check

Lee **solo** la cola (una línea JSON por envío, sin el aviso completo) y llena formularios en el Chrome del usuario. **Nunca pulsa Enviar sin el "sí" del usuario en el chat.** No escribe credenciales, no evade captcha, no usa LinkedIn.

Comandos desde la raíz del proyecto: `python -m coworker <cmd>`.

## Pasos

1. **Cola aprobada.** `cola --estado ok --json` (si hay ids como argumento, filtra a esos). Si está vacía, indica que el usuario debe correr `coworker ok <id>` y termina. Nunca ejecutes `ok` tú: es el primer check del usuario.
2. **Herramientas.** Carga las de Chrome en un solo ToolSearch. Si no están disponibles, avisa y detente.
3. **Por cada envío**, uno a la vez:
   - Abre el `enlace` en una pestaña nueva.
   - Llena el formulario; sube el CV (`cv`); pega el texto de `mensaje` sin reformularlo. Los datos fijos salen de `config/perfil.yaml`, sección `postulacion:`.
   - **Resumen en el chat (3 líneas):** empresa · rol · campos llenos · CV adjunto. Espera el "sí".
   - Con el "sí": pulsa Enviar, verifica la confirmación y ejecuta `enviada <id> --nota "<confirmación>"`. Si falla: `enviada <id> --fallo --nota "<motivo>"`.
4. **Casos especiales**
   - Canal `correo`: deja un borrador con el CV adjunto; nunca lo envíes.
   - Canal `manual`: omite y avisa que va a mano.
   - Captcha, login vencido, campo obligatorio sin dato u otra sorpresa: detente y pregunta. Si el mismo paso falla dos veces, reporta.
5. **Cierre.** Muestra `cola --todas`.

## Reglas
- Un "sí" aplica a **un** envío.
- No inventes respuestas: si el dato no está en el mensaje ni en `perfil.yaml`, pregunta.
