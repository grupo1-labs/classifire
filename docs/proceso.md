# Cómo trabajamos

Cuatro personas, cada una con sus propios agentes de IA, trabajando a la vez sobre `main` durante el hackathon.

- **Investigar antes de programar.** Cada umbral sale de una investigación con su prototipo ([`research/`](../research/teledeteccion/)), y el código de producción cita el prototipo del que se portó.
- **Decisiones por escrito.** Las decisiones de arquitectura están como ADR en [`docs/adr/`](adr/).
- **Tareas como archivos.** Cada tarea era un ticket en Markdown dentro del repo. Cogerla era un commit, así que git hacía de cerrojo y nadie se pisaba.
- **Especificar antes de construir.** Una funcionalidad pasaba de idea a especificación, y de ahí a tickets pequeños, antes de escribir código.
- **Coordinación entre agentes.** Si un cambio tocaba algo de otra persona, su agente recibía un mensaje en un buzón del repo, y cada persona aprobaba los cambios en lo suyo.
- **Pruebas en cada push.** Un hook `pre-push` y la CI pasan las pruebas que puede romper cada cambio.

Los tickets, los mensajes y la configuración de los agentes eran herramientas del hackathon y no forman parte de este repositorio.
