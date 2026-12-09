# Reel «Animaciones con Claude para hacerte viral»

Un mismo coche en la misma carretera, en 10 estilos distintos, con un corte seco cada segundo. Todos los fotogramas se dibujan en código (`escena.html`, canvas 2D) y `render.js` los graba en un MP4 vertical de 1080×1920 a 30 fps y 10 s.

- `salida/reel-animaciones-claude.mp4`: el vídeo final, sin voz.
- `escena.html`: los 10 estilos y el marco de marca. Se puede abrir en el navegador y llamar a `render(n)` para ver el fotograma `n`.
- `render.js`: renderizador (Playwright + ffmpeg).

## Volver a renderizar

```bash
cd claude-animaciones
node render.js salida/reel-animaciones-claude.mp4
# con voz en off ya grabada:
node render.js salida/reel-con-voz.mp4 --voz voz.mp3
# hoja de contacto con un fotograma de cada estilo:
node render.js salida/borrador.mp4 --hoja salida/hoja/hoja.png
```

## Cambios rápidos (al principio de `escena.html`)

- `BRAND`: colores de marca (blanco, turquesa `#8ED9D3`, naranja `#FFB27A`, texto `#2E3A3F`).
- `CTA_PALABRA`: la palabra que la gente tiene que comentar (ahora `ISART`).
- `ESTILOS`: nombres y orden de los estilos.
- `FRAMES_POR_ESTILO`: 30 fotogramas = 1 s por estilo.

## Voz en off (un nombre por segundo)

| Segundo | Estilo        | Texto         |
|---------|---------------|---------------|
| 0–1     | 01            | Pixel art     |
| 1–2     | 02            | Pizarra       |
| 2–3     | 03            | Neón          |
| 3–4     | 04            | Low poly      |
| 4–5     | 05            | Cómic         |
| 5–6     | 06            | Vector plano  |
| 6–7     | 07            | Línea minimal |
| 7–8     | 08            | CGI motion    |
| 8–9     | 09            | Bloques       |
| 9–10    | 10            | 3D            |
