import type { Box, Place } from "./simulation";

const WIDTH = 900;
const HEIGHT = 420;

/** Evenly spaced places that fill the shape of a number, one for each dot. */
export function numberShape(text: string, dots: number, box: Box): Place[] {
  const { filled, width } = drawText(text);
  let gap = 120;
  let points = pointsInside(filled, gap);
  while (points.length < dots && gap > 1.5) points = pointsInside(filled, (gap *= 0.985));
  const scale = Math.min(box.width / width, box.height / HEIGHT);
  const left = box.x + (box.width - WIDTH * scale) / 2;
  const top = box.y - (box.height - HEIGHT * scale) / 2;
  return Array.from({ length: dots }, (_, i) => {
    const point = points[Math.floor((i * points.length) / dots)] ?? { x: WIDTH / 2, y: HEIGHT / 2 };
    return { x: left + point.x * scale, y: top - point.y * scale, size: gap * scale * 0.42 };
  });
}

function drawText(text: string): { filled: (x: number, y: number) => boolean; width: number } {
  const sheet = document.createElement("canvas");
  sheet.width = WIDTH;
  sheet.height = HEIGHT;
  const pen = sheet.getContext("2d", { willReadFrequently: true })!;
  let size = 440;
  do {
    pen.font = `700 ${size}px Bahnschrift, "DIN Alternate", "Segoe UI", sans-serif`;
    size -= 10;
  } while (pen.measureText(text).width > WIDTH - 20);
  pen.textAlign = "center";
  pen.textBaseline = "middle";
  pen.fillText(text, WIDTH / 2, HEIGHT / 2 + 15);
  const pixels = pen.getImageData(0, 0, WIDTH, HEIGHT).data;
  return {
    filled: (x, y) => (pixels[(Math.floor(y) * WIDTH + Math.floor(x)) * 4 + 3] ?? 0) > 128,
    width: pen.measureText(text).width,
  };
}

function pointsInside(filled: (x: number, y: number) => boolean, gap: number) {
  const points: { x: number; y: number }[] = [];
  let odd = false;
  for (let y = gap / 2; y < HEIGHT; y += gap * 0.87, odd = !odd) {
    for (let x = gap / 2 + (odd ? gap / 2 : 0); x < WIDTH; x += gap) {
      if (filled(x, y)) points.push({ x, y });
    }
  }
  return points;
}
