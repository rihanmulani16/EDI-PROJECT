/** FxBackground — light ambient layer: a soft 3D-projected perspective grid
 *  fading toward the horizon, drifting translucent particles and gentle light
 *  gradients. Honors prefers-reduced-motion (static frame). */
import { useEffect, useRef } from "react";

interface Particle {
  x: number;
  y: number;
  z: number;
  vz: number;
  tone: string;
}

export default function FxBackground() {
  const canvasRef = useRef<HTMLCanvasElement | null>(null);

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;

    const reduced = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    let raf = 0;
    let w = 0;
    let h = 0;
    let t = 0;

    const resize = () => {
      const dpr = Math.min(window.devicePixelRatio || 1, 2);
      w = window.innerWidth;
      h = window.innerHeight;
      canvas.width = w * dpr;
      canvas.height = h * dpr;
      canvas.style.width = `${w}px`;
      canvas.style.height = `${h}px`;
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    };
    resize();
    window.addEventListener("resize", resize);

    const particles: Particle[] = Array.from({ length: 46 }, () => ({
      x: (Math.random() - 0.5) * 2200,
      y: (Math.random() - 0.5) * 1300,
      z: 60 + Math.random() * 900,
      vz: 0.22 + Math.random() * 0.6,
      tone: Math.random() < 0.7 ? "47, 111, 176" : "122, 91, 181",
    }));

    const project = (x: number, y: number, z: number) => {
      const f = 620;
      const s = f / Math.max(z, 40);
      return { sx: w / 2 + x * s, sy: h / 2 + y * s, s };
    };

    const drawGrid = () => {
      const horizonY = h * 0.58;
      ctx.lineWidth = 1;
      for (let i = -12; i <= 12; i++) {
        const x3 = i * 160;
        const near = project(x3, 340, 60);
        const far = project(x3, 340, 1300);
        const grad = ctx.createLinearGradient(near.sx, near.sy, far.sx, far.sy);
        grad.addColorStop(0, "rgba(47,111,176,0.10)");
        grad.addColorStop(1, "rgba(47,111,176,0.01)");
        ctx.strokeStyle = grad;
        ctx.beginPath();
        ctx.moveTo(near.sx, Math.max(near.sy, horizonY - 2));
        ctx.lineTo(far.sx, horizonY);
        ctx.stroke();
      }
      const spacing = 160;
      const scroll = (t * 26) % spacing;
      for (let z = 60 + scroll; z < 1300; z += spacing) {
        const l = project(-1920, 340, z);
        const r = project(1920, 340, z);
        const alpha = 0.10 * (1 - z / 1400);
        ctx.strokeStyle = `rgba(47,111,176,${alpha})`;
        ctx.beginPath();
        ctx.moveTo(l.sx, Math.max(l.sy, horizonY - 1));
        ctx.lineTo(r.sx, Math.max(r.sy, horizonY - 1));
        ctx.stroke();
      }
    };

    const drawParticles = (dt: number) => {
      for (const p of particles) {
        if (!reduced) {
          p.z -= p.vz * dt * 0.05;
          if (p.z < 50) {
            p.z = 950;
            p.x = (Math.random() - 0.5) * 2200;
            p.y = (Math.random() - 0.5) * 1300;
          }
        }
        const { sx, sy, s } = project(p.x, p.y, p.z);
        if (sx < -50 || sx > w + 50 || sy < -50 || sy > h + 50) continue;
        const r = Math.max(1, 2.6 * s * 0.018);
        const a = Math.min(0.22, s * 0.006);
        const glow = ctx.createRadialGradient(sx, sy, 0, sx, sy, r * 8);
        glow.addColorStop(0, `rgba(${p.tone},${a})`);
        glow.addColorStop(1, `rgba(${p.tone},0)`);
        ctx.fillStyle = glow;
        ctx.beginPath();
        ctx.arc(sx, sy, r * 8, 0, Math.PI * 2);
        ctx.fill();
      }
    };

    let last = performance.now();
    const frame = (now: number) => {
      const dt = Math.min(now - last, 64);
      last = now;
      t += dt / 1000;

      ctx.clearRect(0, 0, w, h);

      const wash = ctx.createRadialGradient(w * 0.28, h * 0.16, 0, w * 0.28, h * 0.16, Math.max(w, h) * 0.8);
      wash.addColorStop(0, "rgba(214, 226, 240, 0.55)");
      wash.addColorStop(1, "rgba(244, 246, 250, 0)");
      ctx.fillStyle = wash;
      ctx.fillRect(0, 0, w, h);

      const wash2 = ctx.createRadialGradient(w * 0.86, h * 0.22, 0, w * 0.86, h * 0.22, Math.max(w, h) * 0.7);
      wash2.addColorStop(0, "rgba(223, 216, 242, 0.4)");
      wash2.addColorStop(1, "rgba(244, 246, 250, 0)");
      ctx.fillStyle = wash2;
      ctx.fillRect(0, 0, w, h);

      drawGrid();
      drawParticles(dt);

      if (!reduced) raf = requestAnimationFrame(frame);
    };
    raf = requestAnimationFrame(frame);

    return () => {
      cancelAnimationFrame(raf);
      window.removeEventListener("resize", resize);
    };
  }, []);

  return <canvas ref={canvasRef} className="fx-canvas" aria-hidden data-testid="fx-background" />;
}
