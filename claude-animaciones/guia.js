// Genera pack/guia-animaciones-claude.pdf (prompts + miniaturas) con el branding de la marca.
const { chromium } = require('playwright');
const path = require('path'), fs = require('fs');
const dir = path.join(__dirname, 'pack');
const mini = n => 'data:image/png;base64,' + fs.readFileSync(path.join(dir, 'miniaturas', n + '.png')).toString('base64');

const BASE = `Crea una animación en un único archivo HTML con un <canvas> vertical de 1080 × 1920 (formato 9:16) que se reproduzca en bucle infinito.

Escena: un coche rojo, visto de perfil, avanza hacia la derecha por una carretera. El fondo (cielo, montañas, árboles y las líneas discontinuas de la carretera) se desplaza en sentido contrario a distintas velocidades (parallax) para dar sensación de velocidad. Las ruedas giran y el coche rebota ligeramente.

Dibújalo todo con código: sin imágenes, sin vídeos y sin librerías externas. Abajo, centrado, escribe el nombre del estilo como etiqueta.

Estilo visual: [PEGA AQUÍ EL ESTILO]`;

const ESTILOS = [
  ['01-pixel-art', 'Pixel art', 'Pixel art retro: dibuja la escena a baja resolución y escálala sin suavizado para que se vean los píxeles. Cielo a franjas rosas, sol naranja, montañas moradas, árboles cuadrados y un coche rojo pixelado. Etiqueta «PIXEL ART» en fuente pixelada blanca.'],
  ['02-pizarra', 'Pizarra', 'Dibujo con tiza sobre pizarra verde oscura: trazos blancos irregulares repetidos 2-3 veces con un pequeño desplazamiento, que «tiemblan» unas 10 veces por segundo. Coche relleno de rojo apagado con contorno de tiza. Etiqueta «estilo pizarra» en minúsculas y cursiva.'],
  ['03-neon', 'Neón', 'Neón sobre fondo negro: solo contornos con brillo (shadowBlur). Coche cian, árboles triangulares verdes, montañas moradas, bordes de la carretera magenta, rejilla azul en el suelo y estrellas. Etiqueta «neón» con resplandor azul.'],
  ['04-low-poly', 'Low poly', 'Videojuego 3D de los 2000 en low poly: todo hecho con triángulos de color plano y dos tonos por cara (luz y sombra), niebla en la distancia y un marcador de juego arriba con la velocidad en km/h y unos puntos que suben sin parar. Etiqueta «LOW POLY» en azul con borde blanco.'],
  ['05-comic', 'Cómic', 'Viñeta de cómic: cielo azul con trama de puntos de semitono, rayos de luz, contornos negros gruesos en todo, líneas cinéticas detrás del coche y un bocadillo con la onomatopeya «¡ZUUM!». Etiqueta «CÓMIC» amarilla con borde rojo grueso.'],
  ['06-vector-plano', 'Vector plano', 'Ilustración vectorial plana (flat design): cielo crema, sol naranja, nubes redondeadas, colinas verdes, valla blanca, carretera gris oscuro y franja amarilla abajo. Coche rojo con techo blanco, sin sombras ni degradados. Etiqueta «Vector plano» en una pastilla naranja.'],
  ['07-linea-minimal', 'Línea minimal', 'Dibujo minimalista de línea fina negra sobre papel crema con textura muy suave. Solo el coche lleva color (rojo). Etiqueta «LÍNEA MINIMAL» en mayúsculas con mucho espaciado y un punto rojo delante.'],
  ['08-cgi-motion', 'CGI motion', 'Render CGI cinematográfico: cielo degradado morado a rosa, nube rosa esponjosa, montañas nevadas, coche con carrocería metálica en degradado, un reflejo de luz que recorre la chapa, faros encendidos con haz de luz y estela de movimiento. Etiqueta «CGI MOTION» blanca en cursiva con brillo rosa.'],
  ['09-bloques', 'Bloques', 'Mundo de piezas de construcción: todo hecho con ladrillos con «botones» encima, suelo de placa base con relieve, árboles y montañas de bloques, coche de ladrillos rojos con un conductor amarillo. Etiqueta «BLOQUES» con cada letra en un ladrillo de un color.'],
  ['10-3d', '3D', 'Render 3D suave: degradados para dar volumen, pinos con sombreado, sombra difusa bajo el coche, coche naranja-rojo con techo blanco y brillos. Etiqueta «3D» grande, blanca, con extrusión roja.'],
];
const esc = s => s.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');

const html = `<!doctype html><html lang="es"><head><meta charset="utf-8"><style>
@page { size: A4; margin: 0; }
:root { --tq:#8ED9D3; --tqs:#EAF8F7; --or:#FFB27A; --tx:#2E3A3F; --mu:#6B7A7F; }
* { box-sizing: border-box; }
body { margin:0; font-family: Inter, sans-serif; color: var(--tx); }
.pag { width:210mm; height:297mm; padding:22mm 20mm; page-break-after: always; position: relative; overflow: hidden; }
.pag:last-child { page-break-after: auto; }
h1 { font-family: "Inter Display"; font-weight: 800; font-size: 40pt; line-height: 1.05; margin: 0 0 8mm; letter-spacing: -0.5pt; }
h2 { font-family: "Inter Display"; font-weight: 800; font-size: 22pt; margin: 0 0 5mm; }
.res { background: linear-gradient(transparent 55%, var(--or) 55%, var(--or) 92%, transparent 92%); font-style: italic; }
p, li { font-size: 11.5pt; line-height: 1.55; }
.kicker { font-family: "JetBrains Mono"; font-size: 10pt; letter-spacing: 1.5pt; color: #3E9C95; text-transform: uppercase; margin-bottom: 4mm; }
.portada { background: #fff; display:flex; flex-direction:column; justify-content:center; }
.mosaico { display:grid; grid-template-columns: repeat(5, 1fr); gap: 3mm; margin: 10mm 0; }
.mosaico img { width:100%; border-radius: 3mm; border: 1.2pt solid var(--tq); }
.caja { background: var(--tqs); border: 1.2pt solid var(--tq); border-radius: 5mm; padding: 6mm 7mm; }
pre { white-space: pre-wrap; font-family: "JetBrains Mono"; font-size: 9.5pt; line-height: 1.5; margin: 0; }
ol { padding-left: 6mm; } li { margin-bottom: 2.5mm; }
.estilos { display:grid; grid-template-columns: 1fr 1fr; gap: 7mm 8mm; }
.est { display:flex; gap: 4mm; }
.est img { width: 30mm; height: 45.8mm; object-fit: cover; border-radius: 3mm; border: 1.2pt solid var(--tq); flex: none; }
.est .n { font-family:"JetBrains Mono"; font-size: 8.5pt; color: #3E9C95; letter-spacing: 1pt; }
.est h3 { margin: 1mm 0 2mm; font-size: 14pt; font-weight: 800; }
.est p { font-size: 9.2pt; line-height: 1.45; margin: 0; }
.pie { position:absolute; bottom: 12mm; left: 20mm; right: 20mm; font-size: 9pt; color: var(--mu); display:flex; justify-content: space-between; }
.pastilla { background: var(--or); border-radius: 99px; padding: 0.5mm 3mm; font-weight: 800; font-style: normal; }
</style></head><body>

<section class="pag portada">
  <div class="kicker">Guía gratuita · 10 estilos</div>
  <h1>Animaciones con Claude para <span class="res">hacerte viral</span></h1>
  <p style="font-size:14pt;max-width:150mm">El mismo coche, la misma carretera y 10 estilos distintos. Ninguna sale de un generador de vídeo: Claude escribe cada fotograma en código. Sin After Effects, sin animador y sin vídeos de stock.</p>
  <div class="mosaico">${ESTILOS.map(e => `<img src="${mini(e[0])}">`).join('')}</div>
  <p>En este pack tienes los <b>10 clips en vídeo</b>, listos para usar, y esta guía con los <b>prompts exactos</b> para crearlas tú, cambiando el coche por tu producto, tu logo o lo que quieras.</p>
  <div class="pie"><span>Animaciones con Claude</span><span>1</span></div>
</section>

<section class="pag">
  <div class="kicker">Paso a paso</div>
  <h2>Cómo crear tu animación</h2>
  <ol>
    <li>Entra en <b>claude.ai</b> y abre una conversación nueva.</li>
    <li>Copia el <b>prompt base</b> de abajo y sustituye la última línea por el estilo que quieras (página siguiente).</li>
    <li>Claude te devuelve la animación en un archivo HTML y la verás moverse directamente en la conversación. Si algo no te convence, pídeselo con tus palabras: «más rápido», «el coche azul», «quita las nubes»…</li>
    <li>Para convertirla en vídeo, ponla a pantalla completa y <b>grábala con la grabadora de pantalla</b> del móvil o del ordenador. Unos segundos bastan, porque se repite en bucle.</li>
    <li>Súbela como reel con un texto en pantalla que enganche en el primer segundo.</li>
  </ol>
  <div class="caja" style="margin-top:6mm">
    <div class="kicker" style="margin-bottom:3mm">Prompt base · cópialo entero</div>
    <pre>${esc(BASE)}</pre>
  </div>
  <p style="margin-top:6mm"><b>Truco:</b> cambia «un coche rojo» por lo que vendes (una taza, unas zapatillas, tu logo…) y tendrás una animación de marca única en 10 estilos.</p>
  <div class="pie"><span>Animaciones con Claude</span><span>2</span></div>
</section>

${[[0, 6], [6, 10]].map(([a, b], k) => `<section class="pag">
  <div class="kicker">Los 10 estilos${k ? ' · continuación' : ''}</div>
  <h2>${k ? 'Y cuatro estilos más' : 'Pega uno de estos al final del prompt'}</h2>
  <div class="estilos">
  ${ESTILOS.slice(a, b).map((e, j) => { const i = a + j; return `<div class="est"><img src="${mini(e[0])}"><div><div class="n">ESTILO ${String(i + 1).padStart(2, '0')} / 10</div><h3>${e[1]}</h3><p>${esc(e[2])}</p></div></div>`; }).join('')}
  </div>
  <div class="pie"><span>Animaciones con Claude</span><span>${3 + k}</span></div>
</section>`).join('')}

<section class="pag portada">
  <div class="kicker">¿Lo hacemos por ti?</div>
  <h1>Tu marca, en <span class="res">movimiento</span></h1>
  <p style="font-size:13pt;max-width:150mm">Si prefieres no tocar nada, nosotras diseñamos las animaciones con tus colores y tu producto, y las convertimos en reels listos para publicar.</p>
  <div class="caja" style="max-width:150mm;margin-top:4mm"><p style="margin:0;font-size:13pt">Escríbenos por mensaje directo con la palabra <span class="pastilla">QUIERO</span> y te contamos cómo trabajamos.</p></div>
  <div class="pie"><span>Animaciones con Claude</span><span>5</span></div>
</section>
</body></html>`;

(async () => {
  const b = await chromium.launch(); const p = await b.newPage();
  await p.setContent(html, { waitUntil: 'load' });
  await p.evaluate(() => document.fonts.ready);
  await p.pdf({ path: path.join(dir, 'guia-animaciones-claude.pdf'), format: 'A4', printBackground: true });
  await p.screenshot({ path: path.join(require('os').tmpdir(), 'guia-preview.png'), fullPage: true });
  await b.close(); console.log('PDF listo');
})();
