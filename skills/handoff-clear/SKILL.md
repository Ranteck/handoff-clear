---
name: handoff-clear
description: Usar cuando el usuario pide un traspaso o handoff ("resumen para el clear", "voy a hacer clear", "pasame el contexto", "prompt para la sesión nueva"), cuando se aprueba un intent y la implementación sigue en otra sesión, o cuando se cierra una tarea grande y conviene arrancar limpio.
---

# Traspaso a una sesión nueva

La sesión nueva carga sola CLAUDE.md y la memoria; `intent/` y git, no. El prompt lleva solo lo que se perdería.

## Pasos

1. **Juntar el estado, sin pedírselo al usuario:**
   - los commits de la sesión y lo que quedó sin commitear o sin pushear; sin repo git, los archivos creados o modificados;
   - el registro de avance del plan activo, si existe;
   - lo que se tocó fuera del repo (tareas, registros, documentos), con la hora de la última actualización;
   - las decisiones o restricciones del usuario que no estén escritas: guardarlas primero según su alcance (intent de la feature, instrucciones del proyecto o globales, o memoria), con OK del usuario antes de editar instrucciones o un intent aprobado.
   - Si sos orquestador, antes de abrir la nueva agregá a `intent/<feature>/avance.md` (`intent/avance.md` en el raíz) una sección `## <fecha> · traspaso · sesión <id>` con decisiones, descartes con motivo, hallazgos abiertos y lo próximo, sin secretos ni datos personales. Commiteá ese archivo antes de traspasar.
2. **Escribir el prompt,** con un máximo de 250 palabras sin contar el encargo citado, y en este orden:
   - una línea con el proyecto, la rama si hay git y la skill de proceso que hay que usar;
   - **Leer primero:** solo la ruta del intent vigente o, si no hay, el encargo del usuario citado textual. Es la única descripción de la idea en el prompt.
   - **Estado:** qué quedó hecho, con el rango de commits o los archivos tocados, y si está pusheado; si hay una orquestación en curso, cómo retomarla (en Orca, `run-use --id <run>`) y qué workers siguen pendientes; si hay supervisor, la línea que indica la skill `supervisar`;
   - **Fuera del repo:** solo lo que cambió en la sesión;
   - **Lo próximo:** la tarea siguiente y cómo arrancarla;
   - **Pendientes:** solo los que no están en un archivo, o dónde están. Si esta pestaña se cierra después del traspaso, van siempre, fuera del tope de palabras: preguntas sin respuesta, avisos charlados, workers activos, despertadores (`CronList`), procesos de fondo con su comando (sin secretos) y tu `$ORCA_TERMINAL_HANDLE`. Si sos orquestador, anotalos también en el registro. Si sigue abierta (p. ej., un supervisor que abre un orquestador), no los pases: siguen acá;
   - Si esta pestaña se cierra y hay despertadores o procesos de fondo, esta línea: "No los relances todavía. Al arrancar, corré en segundo plano `until l=$(orca terminal list --limit 10000 --json) && grep -q '"ok": *true' <<<"$l" && ! grep -q '"handle": *"<handle vieja>"' <<<"$l"; do sleep 5; done` y, cuando termine, relanzalos.";
   - Si sos orquestador, incluí siempre en el prompt esta línea literal, completando la ruta del `avance.md` recién commiteado, el perfil y el id, aunque ya estén en ese archivo: **Registro de traspaso:** `<ruta del avance.md>`; consultá la sesión vieja solo si falta un dato: `<perfil> --resume <id>`;
   - **Al arrancar:** "Antes de planear o delegar, devolvé en tres líneas el objetivo, los límites y el próximo paso. Preguntá solo si falta algo o hay contradicciones." Si hay una orquestación en curso, sumá antes: "Retomala y revisá su bandeja; no crees otra ni relances workers."
3. **Abrirlo en una pestaña nueva de Orca** con `/orca-cli`: usá `orca terminal create` (no `agent launch`, que no elige perfil) en la carpeta del proyecto —el worktree actual, o `--worktree <selector>` si hace falta indicarla; no existe `--cwd`— con el comando exacto del perfil de Claude fijado en el alta o, si el alta no lo fija, por la skill que pide el traspaso o el usuario (sin abreviarlo ni inventar alias). Si nadie fijó el perfil, usá el de esta sesión: `claude-personal` si `CLAUDE_CONFIG_DIR` termina en `.claude-personal`, si no `claude`. Antes de abrir, avisá siempre en tu pestaña el traspaso y el perfil que usás (también si lo fija el alta), sin preguntar ni escalar. Pasale el prompt desde un archivo temporal (si hay una orquestación que la nueva retoma, el prompt lleva `run-use --id <run>`), con las comillas simples como único envoltorio de `--command`, y con `--effort <nivel>` (el que tus instrucciones fijan para el rol de la sesión nueva) dentro de `--command` antes de `--`, nunca como flag de `terminal create`: `--command '<comando> --effort <nivel> -- "$(cat <archivo>)"' --json`. Si la skill que pide el traspaso fija alguno de estos parámetros, aplicalo:
   - **Segundo plano:** consultá `nivel` del destino, y si devuelve segundo-plano, leé `supervisar/assets/segundo-plano.md` de la skill instalada. Incluí el puntero en el prompt, verificá firmas aplicables (salvo turno-noche) y usá su lanzamiento con `aislado` (también al retomar un caído, con OK). No abras una pestaña normal si frena. En foco rige el comando de arriba. Excepción: el supervisor que se traspasa a sí mismo abre directo en los dos niveles, con el comando de «Contexto» de `supervisar`; orquestadores, workers, revisores y retomas siguen con `aislado`.
   - **Orquestador en foco:** la aceptación explícita del plan en el chat ya vale: marcá `Estado: aceptado` en `plan.md`, commitealo junto al registro y traspasá enseguida en el perfil fijado, sin pedir otro OK. El silencio no acepta. Con pasos creados o, sin supervisor, plan aceptado: `--effort medium --autocompact 500k`; con plan aún no aceptado o pasos ilegibles: `--effort high --autocompact 500k`. Ambos dentro de `--command` antes de `--`. Solo para orquestadores; en segundo plano, mismo esfuerzo/tope tras firma válida del plan, según segundo-plano.md;
   - **perfil:** usá ese comando tal cual, sin preguntarlo;
   - **carpeta:** pasá `--worktree <selector>` a `orca terminal create`;
   - **nombre de sesión:** agregá `-n <nombre>` dentro de `--command`, antes de `--`, con el nombre escrito literal (`--command '<comando> -n <nombre> --effort <nivel> -- "$(cat <archivo>)"' --json`);
   - **que esta pestaña sigue abierta:** no corrés el cierre.

   Después —salvo que la skill que pide el traspaso indique que esta pestaña sigue abierta— cerrá esta pestaña con `orca terminal close --terminal "$ORCA_TERMINAL_HANDLE" --tab`, como última acción, en una llamada aparte de la apertura y de la espera, y solo con la prueba de que la nueva tomó el trabajo: si había orquestación que la nueva retoma con `run-use --id <run>`, repetí en este mismo turno `orca terminal wait --terminal <nueva> --for tui-idle` y después `orca orchestration run-current` acá, en la vieja, hasta que dé `none` o se cumplan 5 minutos en total (limitá cada espera al tiempo restante con `--timeout-ms`). Cerrala solo cuando dé `none`, frenando antes tus procesos de fondo y despertadores (`TaskStop`, `CronDelete`), que hasta entonces siguen corriendo; si al llegar al tope sigue dando el run, dejala abierta, con ellos, y avisá. Sin orquestación, esperá con el mismo `terminal wait` y verificá que `orca terminal read --terminal <nueva>` muestre sus tres líneas. Para `/clear` en este chat o sin Orca, entregalo en un solo bloque de código con: "Pegalo después de `/clear` o en un chat nuevo."

## Traspaso por contexto

El hook de `supervisar` lo ordena desde el 30 %; no requiere OK.

- Una pregunta abierta al usuario no lo demora: pasa a la nueva. Sin cuota, `despertador-limite` programa la vuelta y después traspasás.
- Una sola pestaña de traspaso: para abrir otra, cerrá antes la anterior.
- Si el hook rechaza crear el worktree de una mudanza, traspasá en la carpeta actual: la nueva hace la mudanza.
- Aviso «el traspaso de … no se completó»: con a) Reintentar, cerrá la pestaña fallida y abrí otra; con b) Dejarla así, seguís sin poder lanzar.

## Reglas

- Nada de secretos ni datos personales: el prompt se pega en un chat.
- Hechos, no relato: commits, estados y archivos, no lo que se fue probando.
- Lo que quedó a medias va primero en "Lo próximo", con el motivo.
- Lo que no se verificó en la sesión se dice así ("tareas sin revisar en esta sesión"), no se supone.
- `scripts/contexto` lee la ventana desde `context-window/<session_id>` (escrita por `statusline.sh`), con respaldo en env/settings (`CLAUDE_CODE_MAX_CONTEXT_TOKENS`, `CLAUDE_CODE_DISABLE_1M_CONTEXT`, `CLAUDE_CODE_AUTO_COMPACT_WINDOW`) y el modelo del último mensaje.
