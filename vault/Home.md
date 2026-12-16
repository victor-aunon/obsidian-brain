---
title: Home
created: 2026-11-03
type: moc
tags: [indice, panel]
---

# Home

Panel de entrada del vault. Una sola vista responde a "qué está abierto" y a "cuánto
espera triaje", sin abrir ninguna carpeta.

## Categorías

- [Projects](obsidian://search?query=path%3AProjects) — trabajo con fecha de fin y una próxima acción.
- [Areas](obsidian://search?query=path%3AAreas) — responsabilidades continuas, sin fecha de fin.
- [Resources](obsidian://search?query=path%3AResources) — material de referencia que no exige acción.
- [Archive](obsidian://search?query=path%3AArchive) — lo terminado o inactivo, conservado tal cual.

## Proyectos activos

La fuente de verdad es el frontmatter de cada nota (`type: project`, `status: active`),
no esta lista. Aquí solo se anota el índice de lo abierto, y se mantiene en la revisión
semanal: se añade al promover un proyecto desde `Inbox/`, se quita al archivarlo.

- Sin proyectos activos todavía.

## Triaje pendiente

`Inbox/` es el único punto de entrada y no tiene límite de elementos, pero sí de
tiempo: nada debe quedarse más de 7 días (`vault-lint` lo avisa como V-11). El número
se actualiza en la revisión semanal, contando los `.md` de `Inbox/`.

- Pendientes de triaje: **0**
