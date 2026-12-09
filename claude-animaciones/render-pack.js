// Renderiza cada estilo como clip suelto (sin marco) para el pack que se envía a quien comenta.
// Uso: node render-pack.js [carpeta-salida] [segundos]
const { chromium } = require('playwright');
const { spawn } = require('child_process');
const path = require('path');
const fs = require('fs');

const slug = s => s.normalize('NFD').replace(/[̀-ͯ]/g, '').toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '');

(async () => {
  const dir = path.resolve(process.argv[2] || 'pack');
  const segundos = Number(process.argv[3] || 5);
  fs.mkdirSync(path.join(dir, 'clips'), { recursive: true });
  fs.mkdirSync(path.join(dir, 'miniaturas'), { recursive: true });

  const browser = await chromium.launch();
  const page = await browser.newPage();
  await page.goto('file://' + path.join(__dirname, 'escena.html'));
  const { FPS } = await page.evaluate(() => window.listo());
  const nombres = await page.evaluate(() => window.nombres());

  for (let i = 0; i < nombres.length; i++) {
    const base = `${String(i + 1).padStart(2, '0')}-${slug(nombres[i])}`;
    const mp4 = path.join(dir, 'clips', base + '.mp4');
    const ff = spawn('ffmpeg', ['-y', '-loglevel', 'error', '-f', 'image2pipe', '-framerate', String(FPS), '-i', '-',
      '-c:v', 'libx264', '-pix_fmt', 'yuv420p', '-crf', '18', '-movflags', '+faststart', mp4], { stdio: ['pipe', 'inherit', 'inherit'] });
    for (let f = 0; f < segundos * FPS; f++) {
      const buf = Buffer.from(await page.evaluate(([i, f]) => window.renderSolo(i, f), [i, f]), 'base64');
      if (f === 20) fs.writeFileSync(path.join(dir, 'miniaturas', base + '.png'), buf);
      if (!ff.stdin.write(buf)) await new Promise(r => ff.stdin.once('drain', r));
    }
    ff.stdin.end();
    const code = await new Promise(r => ff.on('exit', r));
    if (code) throw new Error('ffmpeg falló en ' + base);
    console.log('✓', base);
  }
  await browser.close();
})();
