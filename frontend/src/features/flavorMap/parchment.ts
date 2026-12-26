/** Pixel-art parchment textures for the flavor map (owner's prototype): a 48 px tile of
 * speckles in a few close shades, generated once with a fixed seed. Returns data URLs,
 * or null where there's no 2D canvas (tests). The CSP allows `data:` images. */
const LIGHT = { base: "#f2e8d6", shades: ["#efe3ce", "#f5ecdc", "#eaddc7", "#f8eedf"] };
const DARK = { base: "#221f19", shades: ["#26221c", "#1f1c17", "#2a261f", "#1d1a15"] };

let cached: { light: string; dark: string } | null | undefined;

function draw(palette: { base: string; shades: string[] }): string | null {
  const canvas = document.createElement("canvas");
  canvas.width = canvas.height = 48;
  const ctx = canvas.getContext("2d");
  if (!ctx) return null;
  let seed = 197;
  const random = (): number => {
    seed = (Math.imul(seed, 1664525) + 1013904223) >>> 0;
    return seed / 4294967296;
  };
  ctx.fillStyle = palette.base;
  ctx.fillRect(0, 0, 48, 48);
  for (let i = 0; i < 310; i += 1) {
    ctx.fillStyle = palette.shades[Math.floor(random() * palette.shades.length)] ?? palette.base;
    ctx.fillRect(
      Math.floor(random() * 48),
      Math.floor(random() * 48),
      1 + Math.floor(random() * 3),
      1 + Math.floor(random() * 2),
    );
  }
  return canvas.toDataURL();
}

export function parchmentTextures(): { light: string; dark: string } | null {
  if (cached !== undefined) return cached;
  // jsdom has no canvas and logs an error for getContext; skip it there.
  if (/jsdom/i.test(navigator.userAgent)) {
    cached = null;
    return cached;
  }
  const light = draw(LIGHT);
  const dark = draw(DARK);
  cached = light && dark ? { light, dark } : null;
  return cached;
}
