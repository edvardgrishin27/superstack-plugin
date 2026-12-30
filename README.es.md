[🇷🇺 Русский](README.md) · [🇬🇧 English](README.en.md) · [🇨🇳 中文](README.zh.md) · 🇪🇸 Español

<p align="center">
<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/logo-dark-es.png">
  <img src="assets/logo-light-es.png" alt="SUPERSTACK" width="620">
</picture>
</p>

### Un agente de IA que nunca dice «listo» hasta que está demostrado

**Describe un producto con tus palabras. Recibe una versión que funciona y la dirección para abrirla. Lo da por terminado una comprobación, no el modelo.**

[![version](https://img.shields.io/badge/version-0.20.1-1f6feb)](.claude-plugin/marketplace.json)
[![tests](https://img.shields.io/badge/tests-3383-2ea043)](tests)
[![mutations](https://img.shields.io/badge/mutations-1224-8957e5)](tests/mutations/)
[![python](https://img.shields.io/badge/python-3.8%2B-3776ab)](#requisitos)
[![dependencies](https://img.shields.io/badge/dependencies-none-555555)](#requisitos)
[![license](https://img.shields.io/badge/license-MIT-97ca00)](LICENSE)
[![Claude Code plugin](https://img.shields.io/badge/Claude%20Code-plugin-d97757)](#inicio-rápido)
[![build](https://github.com/edvardgrishin27/superstack-plugin/actions/workflows/gates.yml/badge.svg)](https://github.com/edvardgrishin27/superstack-plugin/actions/workflows/gates.yml)

## Qué recibes

SUPERSTACK es un plugin. Escribes una frase, por ejemplo
*«quiero una web para reservar cita en la peluquería»*, y recibes una versión
que funciona. No hace falta programar. Al final llega un informe con la sección
**«Cómo abrirlo»** y el enlace al producto terminado.

El plugin funciona en tres programas.

- **Claude Code.** La instalación está más abajo, en «Inicio rápido».
- **Google Antigravity.** El 5 de diciembre de 2026 una ejecución real llegó de la petición a un sitio terminado y pasó todas las comprobaciones. La instalación está en `plugins/superstack/hosts/antigravity/INSTALL.md`.
- **DeepSeek Harness.** La misma ejecución real del 5 de diciembre de 2026, también aprobada por todas las comprobaciones. La instalación está en `plugins/superstack/hosts/deepseek/INSTALL.md`.

Para Codex hay un paquete hecho, instalación en `plugins/superstack/hosts/codex/INSTALL.md`.

Las cifras de las insignias las escribe el script de publicación a partir del
resultado de la comprobación completa. La descripción técnica completa está en
la [versión en inglés](README.en.md).

## Qué resuelve

Un agente de IA escribe código rápido, pero decide él solo cuándo el trabajo
está terminado. De ahí vienen los problemas de siempre. SUPERSTACK resuelve cada
uno con un mecanismo propio, y cada mecanismo está en un archivo que puedes abrir.

| Lo que suele salir mal | Cómo se resuelve |
| --- | --- |
| El agente dice «listo» y la web no se abre | El trabajo se cierra cuando pasan las comprobaciones automáticas del proyecto. Lo que se diga en el chat no cuenta. Tras tres intentos fallidos el agente se detiene y «no se arregló» queda en la primera línea del informe. La web terminada se abre sola |
| La mitad de lo que pediste se perdió por el camino | Tu frase se guarda palabra por palabra y cada requisito lleva número. Un requisito solo se quita con tus propias palabras |
| El revisor da por bueno el mismo plan con el que se construyó | El agente de aceptación solo ve tu petición y el resultado. No recibe el plan |
| El agente decide por ti que el plan está aprobado | Tu «sí» al plan sale solo de tus propios mensajes. Hasta que lo dices, no se escribe código |
| Un cambio rompió algo que funcionaba | Antes de cada cambio se toma una instantánea. «Déjalo como estaba» la restaura con una frase |
| No sabes qué está pasando ni cuánto falta | Una página de progreso en el navegador. Su cifra principal solo cuenta lo que la máquina verificó |
| La web se rompe en la página real | La web terminada se abre en un navegador y se comprueba. El texto no se sale ni se superpone, las imágenes no están rotas, los nombres y precios largos no rompen el diseño y en el móvil no hace falta ampliar. La casilla de consentimiento tiene tamaño normal |
| La web parece una plantilla típica de IA | Antes de construir eliges una dirección y ves los tableros de diseño. Los colores y las fuentes pasan al código tal cual. 60 reglas contra el aspecto de plantilla revisan la página terminada en el móvil y en el portátil. El código comprueba 54, un juez aparte mira las capturas para las otras 6. Cada hallazgo indica su lugar en la página |
| Explicar tu gusto de nuevo cada vez | Tu gusto («títulos grandes», «sin tarjetas») y tus excepciones a propósito se guardan con tus palabras. Las páginas siguientes las respetan |
| La web presenta datos inventados sobre tu negocio como ciertos | Un dato que no dijiste (titulación, dirección, precios, reseñas) lleva la etiqueta «Ejemplo» o queda como hueco visible. La comprobación de la página detecta el que no está marcado |
| Tras una pausa todo empieza de cero | El trabajo sigue desde el mismo punto. Antes de empezar, el plugin pregunta solo lo que sabes tú |
| Respuestas llenas de jerga | Las respuestas se escriben en lenguaje sencillo. En ruso, la jerga prohibida la detecta el código |

## Cómo se ve el trabajo

<p align="center">
<a href="assets/dash-now-en-dark.jpg"><picture><source media="(prefers-color-scheme: dark)" srcset="assets/dash-now-en-dark.jpg"><img src="assets/dash-now-en-light.jpg" alt="Escribiendo el código: qué parte se construye y cuánto falta" width="32%"></picture></a>
<a href="assets/dash-waiting-en-dark.jpg"><picture><source media="(prefers-color-scheme: dark)" srcset="assets/dash-waiting-en-dark.jpg"><img src="assets/dash-waiting-en-light.jpg" alt="Te necesita: el panel te llama cuando es tu turno" width="32%"></picture></a>
<a href="assets/dash-done-en-dark.jpg"><picture><source media="(prefers-color-scheme: dark)" srcset="assets/dash-done-en-dark.jpg"><img src="assets/dash-done-en-light.jpg" alt="Informe: ambas partes verificadas por una máquina" width="32%"></picture></a>
</p>

El panel de progreso se abre en el navegador integrado de Claude Code y se actualiza solo. A la izquierda ves qué se hace y cuánto falta. En el centro el panel te llama cuando es tu turno. A la derecha está el informe, con cada parte verificada por una máquina. Es la página real con datos de una ejecución del banco de pruebas, un formulario de inscripción de dos partes. Las capturas están traducidas. Un botón cambia entre tema oscuro y claro.

<p align="center">
<a href="assets/dash-words-en-dark.jpg"><picture><source media="(prefers-color-scheme: dark)" srcset="assets/dash-words-en-dark.jpg"><img src="assets/dash-words-en-light.jpg" alt="El libro de registro: tus palabras a la izquierda, cómo lo confirmó la máquina a la derecha" width="100%"></picture></a>
</p>

El libro de registro está en la misma página. A la izquierda tu petición palabra por palabra; lo que dedujo el sistema va marcado aparte. A la derecha el código de salida de la comprobación y la hora. La cifra «según el asistente» va aparte y nunca se suma a la verificada.

## Cómo funciona

<p align="center">
<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/how-it-works-dark.gif">
  <img src="assets/how-it-works-light.gif" alt="La línea de inspección de SUPERSTACK. Una caja de pedido va desde la petición, pasa por el sello de requisitos, el constructor, el banco de pruebas y la aceptación a ciegas, hasta la bandeja de terminados" width="100%">
</picture>
</p>

La caja del pedido avanza por la línea. **1** tu petición, **2** el sello pone los requisitos numerados, **3** el constructor construye, **4** el banco de pruebas, la compuerta solo se abre en cero, si no, la caja vuelve al constructor, **5** aceptación a ciegas en una cabina cerrada, el revisor solo ve la hoja de la petición, **6** listo, con el enlace en el informe. Al fondo, el freno «para» y el carrete de instantáneas.

Entre la frase y la dirección, el plugin da seis pasos.

1. Guarda tu frase palabra por palabra y pregunta solo lo que nadie más que tú
   sabe. Quién reserva, qué pasa con una reserva doble, qué ve el cliente después.
2. Convierte las respuestas en una lista de requisitos y en una descripción de
   cómo debe funcionar el producto. Dibuja la interfaz en un lienzo y lleva
   colores y tamaños al código con valores exactos.
3. Muestra un plan. La primera línea de código aparece después de tu «sí».
4. Entrega las tareas a un agente programador de una en una. Cada una empieza
   desde cero, sin arrastrar conversaciones anteriores.
5. Ejecuta las comprobaciones del propio proyecto. Mientras no pasen, el trabajo
   no cuenta como terminado.
6. Pide a un agente aparte que lea solo tu petición original y los cambios.
   Responde a una sola pregunta. ¿Se hizo lo que pediste?

### Si algo sale mal

Tres frases que te sacan del apuro. No hay palabras especiales que aprender.

```mermaid
flowchart LR
    U(["Tú"]) -- "«déjalo como estaba»" --> O["/oops<br/>muestra qué volverá<br/>y deshace tras tu «sí»"]
    U -- "«no funciona»" --> X["/fix<br/>busca el primer<br/>eslabón roto"]
    U -- "«para»" --> S["/stop<br/>no empieza ningún paso nuevo<br/>hasta que digas «continúa»"]
```

## Inicio rápido

Abajo está la instalación en Claude Code. Antigravity y DeepSeek Harness
tienen su propia instalación en `plugins/superstack/hosts/`. Pega este texto en tu
Claude Code y él hará el resto.

```
Instálame SUPERSTACK. Ejecuta en la terminal exactamente estos tres comandos,
uno a uno, y no te detengas si el primero sale en rojo:

CLAUDECODE= claude plugin marketplace add edvardgrishin27/superstack-plugin
CLAUDECODE= claude plugin marketplace update superstack
CLAUDECODE= claude plugin install superstack@superstack

Si el primer comando responde "Marketplace 'superstack' is already installed",
no es un error, sigue adelante. Ejecuta siempre el segundo, actualiza la lista
de paquetes. El prefijo CLAUDECODE= es obligatorio. No instales nada más.
Cuando termines, di en una línea que está listo y pide a la persona que cierre
la aplicación por completo (Cmd+Q en Mac) y la vuelva a abrir. Un chat nuevo en
la misma ventana no sirve, los plugins se leen al arrancar.
```

O desde la terminal.

```bash
claude plugin marketplace add edvardgrishin27/superstack-plugin
claude plugin marketplace update superstack
claude plugin install superstack@superstack
```

Después cierra Claude Code por completo, ábrelo de nuevo y escribe lo que
necesitas con palabras normales.

## Comandos

Son siete. No hace falta escribirlos, cada uno responde también a palabras normales.

| Comando | Cómo pedirlo con palabras | Qué hace |
|---|---|---|
| `/go` | «quiero una web de reservas» | Lleva un producto nuevo de una frase a una versión comprobada |
| `/change` | «arregla el botón», «añade un campo» | Un cambio pequeño en algo que ya funciona, con instantánea antes y después |
| `/what` | «dónde estoy», «qué sigue» | Una línea de estado y un siguiente paso |
| `/stop` | «para», y para volver «continúa» | Pausa con una frase, no empieza ningún paso nuevo. El trabajo en curso no se interrumpe |
| `/oops` | «deshaz», «déjalo como estaba» | Devuelve la carpeta del proyecto al estado anterior al cambio y antes muestra qué volverá |
| `/fix` | «no funciona», «otra vez un error» | Revisa los eslabones del sistema en orden, se detiene en el primero roto y propone una acción |
| `/superstack` | «revisa mi instalación» | Revisa cómo está configurado tu Claude Code y no cambia nada sin tu permiso |

## Comparación con otros paquetes conocidos

En la columna de SUPERSTACK se indica un archivo que puedes abrir. Los datos de
los demás salen de su código y sus descripciones del 5 de diciembre de 2026. Lo que no se pudo comprobar se indica tal cual. Las filas siguen lo que promete SUPERSTACK, por eso gana en la mayoría. Donde los demás son más fuertes se ve en la última fila y en la tabla de abajo.

| Qué se compara | SUPERSTACK | Superpowers | Skills Matt Pocock | Spec Kit |
| --- | --- | --- | --- | --- |
| Para quién | quien describe un producto con palabras, y desarrolladores | desarrolladores | ingenieros, así lo dice su descripción | desarrolladores y equipos |
| Quién decide «listo» | **un código de salida**, si es distinto de cero el turno no se cierra; durante la construcción hasta tres intentos (`hooks/verify-gate.py`) | el modelo, según el texto de las reglas | el modelo, según el texto de las reglas | el modelo, el comando de conciliación escribe «Converged» |
| Roturas que deben tumbar las pruebas | **sí**, todas registradas en `tests/mutations/` | no | no | no |
| Pruebas de la propia herramienta | **sí**, la batería completa pasa en un entorno limpio (`tools/gauntlet.py`) | 79 archivos | no encontradas | 401 archivos, pruebas del programa instalador |
| Aceptación a ciegas | **sí**, el revisor solo recibe la petición y los cambios (`tools/blind_accept.py`) | no, el revisor recibe el plan | no, el revisor recibe la especificación | no, compara con especificación, plan y tareas |
| Cifras en el panel | **de archivos**, lo «dicho de palabra» aparte (`tools/progress.py`) | sin panel | sin panel | sin panel |
| «Déjalo como estaba» | **sí**, con una frase, instantánea en cada etapa (`tools/checkpoint.py`) | con una rama de git aparte, sin comando propio | no | no |
| Parar con una palabra | **sí** (`tools/pause.py`) | no | no | no |
| Tu lista de requisitos | **sí**, literal y numerada, solo se quita con tu propia cita (`tools/manifest.py`) | tareas del plan | tareas numeradas | requisitos numerados que escribe el modelo |
| Cómo se empieza | se instala el plugin una vez, luego siete comandos y palabras normales | un plugin, las skills se activan solas | un plugin y una configuración en cada proyecto | un programa aparte en Python, `specify`, luego comandos paso a paso |
| Revisión del diseño | **sí**, 60 reglas contra el aspecto de plantilla, el código comprueba 54 en la página real, un juez revisa 6 en capturas (`tools/craft_check.py`) | bocetos en el navegador mientras se habla, la página terminada no se revisa | no | no |
| Dónde funciona | Claude Code, Google Antigravity y DeepSeek Harness (`plugins/superstack/hosts/`) | Claude Code y otros agentes | Claude Code y otros agentes | Claude Code y otros agentes |

### Cuándo te conviene otro conjunto

| Tu situación | Qué encaja mejor |
| --- | --- |
| Trabajas en otro agente, fuera de la lista de arriba | Los demás también se instalan en otros agentes |
| Necesitas una sola técnica, por ejemplo desarrollo guiado por pruebas, sin todo el recorrido | Una skill suelta del conjunto de Matt Pocock o de Superpowers |
| Quieres llevar tú la especificación y cada tarea a mano | Spec Kit te da el armazón para eso |

## Lo que SUPERSTACK nunca hace

- **No da nada por terminado si las comprobaciones fallan.** Durante la construcción reintenta hasta tres veces, luego se detiene y escribe «no se arregló» en el informe (`hooks/verify-gate.py`, `tools/verify.py`).
- **No escribe código sin tu «sí» al plan.** Ese «sí» lo registra el código a partir del historial de tus mensajes (`tools/said.py`, `tools/handoff.py`).
- **No quita un requisito tuyo sin tus palabras** (`tools/manifest.py`).
- **No borra los ajustes de Claude Code.** Cuarentena en lugar de borrado y copia antes del primer cambio (`tools/apply.py`).
- **No copia tus claves** (`tools/apply.py`, `tools/log.py`).
- **No empieza pasos nuevos después de «para».** El trabajo en curso no se interrumpe (`tools/pause.py`).
- **No muestra cifras que no ha medido** (`tools/progress.py`, `tools/sync_public.py`).

## Requisitos

- **Claude Code**, aplicación de escritorio o terminal.
- **Google Antigravity y DeepSeek Harness.** En ambos, el 5 de diciembre de 2026, una ejecución real llegó de la petición a un sitio terminado y pasó todas las comprobaciones. La instalación y las diferencias de cada programa están en `plugins/superstack/hosts/<programa>/INSTALL.md`.
- **Codex.** El 16 de diciembre de 2026 una ejecución real llegó de la petición a un sitio terminado. Tras la instalación hay que confiar una vez en los hooks de SUPERSTACK, y Codex abre la página en un navegador solo con tu permiso. El panel de progreso se abre en la aplicación, junto al chat. La instalación está en `plugins/superstack/hosts/codex/INSTALL.md`.
- **Python 3.8 o posterior**, el que ya tenga el sistema. Sin dependencias de terceros.
- **macOS y Linux** verificados de principio a fin. En Windows el código está listo, pero nunca se ha hecho una ejecución real.
- El producto responde en el idioma en que escribes. Algunos mensajes que imprimen directamente los hooks y varias herramientas están en ruso.

## Licencia

MIT, consulta [LICENSE](LICENSE).

Partes de las comprobaciones de diseño se basan en trabajo bajo Apache 2.0
(Impeccable) y MIT (skills de Emil Kowalski), ver
[NOTICE](plugins/superstack/NOTICE.md).
