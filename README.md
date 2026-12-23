# handoff-clear

> **Espejo:** este repositorio es un espejo de la carpeta `handoff-clear/` en [Ranteck/project-supervisor](https://github.com/Ranteck/project-supervisor). Los cambios y pull requests se hacen allá; el resto de este README sigue valiendo para instalarlo suelto.

Skill de Claude Code que arma un prompt corto para seguir el trabajo en una sesión nueva, después de un `/clear` o en otro chat.

## Para qué sirve

Las sesiones largas consumen más y, cuando se compactan, pierden las restricciones que solo se dijeron en el chat. Conviene arrancar limpio en cada hito (por ejemplo, al aprobar un intent y pasar a implementarlo) sin perder el hilo. La skill:

1. junta el estado de la sesión: commits o archivos tocados, lo que quedó sin pushear, el avance del plan y lo que se tocó fuera del repo;
2. guarda las decisiones que todavía no estén escritas según su alcance (intent de la feature, instrucciones del proyecto o globales, o memoria), con tu OK antes de editar instrucciones o un intent aprobado;
3. devuelve un prompt de hasta 250 palabras (más el encargo textual, si no hay intent) que apunta al intent en vez de reescribir la idea, y que le pide a la sesión nueva confirmar objetivo, límites y próximo paso antes de arrancar.

Para orquestadores, antes de abrir la nueva sesión commitea en `intent/<feature>/avance.md`
(`intent/avance.md` para el raíz) decisiones, descartes con motivo, hallazgos abiertos y lo
próximo, sin secretos ni datos personales. El prompt cita ese archivo y el comando
`<perfil> --resume <id>`, a consultar solo si falta un dato. Usa `--effort medium` con
pasos creados o, sin supervisor, con el plan aceptado; si no, o si los pasos no se pueden leer,
`--effort high`. Solo los orquestadores llevan además `--autocompact 500k` dentro de `--command`.

La skill lo abre en una pestaña nueva de Orca con el perfil fijado para el traspaso. Si no hay uno fijado, usa el de la sesión actual y avisa cuál usa sin pedir OK: `claude-personal` si `CLAUDE_CONFIG_DIR` termina en `.claude-personal`, o `claude` en los demás casos. Si vas a hacer `/clear` en el mismo chat o no tenés Orca, te lo da para pegar.

## Instalación

```sh
git clone https://github.com/Ranteck/handoff-clear.git ~/Proyectos/handoff-clear
ln -s ~/Proyectos/handoff-clear/skills/handoff-clear ~/.claude/skills/handoff-clear
```

Instalada con el plugin `project-supervisor`, un hook ordena el traspaso al 30 % del contexto a supervisores y orquestadores. Las preguntas, workers, despertadores y procesos de fondo pasan a la sesión nueva, que relanza estos dos últimos cuando se cerró la vieja.

Se invoca con `/handoff-clear` o pidiendo "resumen para el clear".

## Licencia

MIT
