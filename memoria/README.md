# Memoria de FarmacoGen (LaTeX)

Memoria del proyecto **FarmacoGen** para la asignatura *Estándares de Datos Abiertos e Integración de Datos* (Grado en Ingeniería de la Salud, E.T.S. de Ingeniería Informática, Universidad de Málaga, curso 2026-2027), basada en la plantilla de TFG de la UMA.

## Estructura

- `main.tex`: documento principal (`oneside`, con `\include` por capítulo).
- `datos.tex`: título, autores, profesor y metadatos de la portada.
- `packages/core.tex` y `packages/extra.tex`: paquetes, estilo de tablas, `biblatex` y formato de capítulos.
- `pages/`: portada (`02-portada.tex`), resumen en español e inglés (`04-resumen.tex`), índice del cuerpo (`05-cuerpo.tex`), los 8 capítulos y los cuatro archivos de bibliografía (`pages/*.bib`).
- `images/`: figuras vectoriales de la memoria (`fig_arquitectura.pdf`, `fig_modelo_datos.pdf`, `fig_ontologia_owl.pdf`, `fig_gantt_planificacion.pdf`), logos de la UMA y capturas de las vistas HTML y de Protégé 5.6.

## Compilación en local

Desde esta carpeta (`memoria/`), con MiKTeX o TeX Live instalados (`pdflatex` y `biber`):

```bash
pdflatex main.tex
biber main
pdflatex main.tex
pdflatex main.tex
```

Los archivos temporales y `main.pdf` están excluidos en `.gitignore`.

## Compilación en Overleaf

Subir el contenido de `memoria/` a un proyecto de Overleaf y seleccionar **pdfLaTeX**. Si se usa el plan gratuito (límite de 10 s por compilación), se puede descomentar la línea `\includeonly{...}` de `main.tex` para compilar solo el capítulo que se esté editando manteniendo la numeración del documento completo.
