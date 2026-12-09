/** FxBackground — 3D-projected wireframe grid, drifting particle field and
 *  occasional falling data streaks. Rendered on a fixed canvas behind the
 *  console. Honors prefers-reduced-motion (static frame). */
import { useEffect, useRef } from "react";

interface Particle {
  x: number;
  y: number;
  z: number;
  vz: number;
  hue: "neon" | "safe" | "alert" | "bank";
  bank: string;
}

interface Streak {
  x: number;
  y: number;
  speed: number;
  len: number;
  life: number;
}

const PARTICLE_COLORS: Record<Particle["hue"], string> = {
  neon: "0, 224, 255",
  safe: "0, 255, 156",
  alert: "255, 46, 99",
  bank: "179, 136, 255",
};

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

    // --- 3D particle field -------------------------------------------------
    const N = 70;
    const particles: Particle[] = Array.from({ length: N }, () => ({
      x: (Math.random() - 0.5) * 2200,
      y: (Math.random() - 0.5) * 1400,
      z: 60 + Math.random() * 900,
      vz: 0.25 + Math.random() * 0.9,
      hue: (["neon", "neon", "safe", "alert", "bank"] as const)[Math.floor(Math.random() * 5)],
      bank: "A",
    }));

    // --- falling data streaks (matrix-style rainfall) ----------------------
    const streaks: Streak[] = [];
    const spawnStreak = () => {
      if (streaks.length < 14 && Math.random() < 0.045) {
        streaks.push({
          x: Math.random() * w,
          y: -40,
          speed: 2.4 + Math.random() * 4.2,
          len: 60 + Math.random() * 140,
          life: 1,
        });
      }
    };

    // simple perspective projection
    const project = (x: number, y: number, z: number) => {
      const f = 620;
      const s = f / Math.max(z, 40);
      return { sx: w / 2 + x * s, sy: h / 2 + y * s, s };
    };

    const drawGrid = (dt: number) => {
      // horizon grid: z from near to far, moving toward the camera
      const horizonY = h * 0.62;
      ctx.lineWidth = 1;

      // longitudinal lines converging to the vanishing point
      for (let i = -14; i <= 14; i++) {
        const x3 = i * 130;
        const near = project(x3, 320, 60);
        const far = project(x3, 320, 1400);
        const grad = ctx.createLinearGradient(near.sx, near.sy, far.sx, far.sy);
        grad.addColorStop(0, "rgba(0,224,255,0.16)");
        grad.addColorStop(1, "rgba(0,224,255,0.01)");
        ctx.strokeStyle = grad;
        ctx.beginPath();
        ctx.moveTo(near.sx, Math.max(near.sy, horizonY - 2));
        ctx.lineTo(far.sx, horizonY);
        ctx.stroke();
      }

      // transverse lines scrolling toward the camera
      const spacing = 130;
      const scroll = (t * 34) % spacing;
      for (let z = 60 + scroll; z < 1400; z += spacing) {
        const l = project(-1820, 320, z);
        const r = project(1820, 320, z);
        const alpha = 0.16 * (1 - z / 1500);
        ctx.strokeStyle = `rgba(0,224,255,${alpha})`;
        ctx.beginPath();
        ctx.moveTo(l.sx, Math.max(l.sy, horizonY - 1));
        ctx.lineTo(r.sx, Math.max(r.sy, horizonY - 1));
        ctx.stroke();
      }
    };

    const drawParticles = (dt: number) => {
      for (const p of particles) {
        if (!reduced) {
          p.z -= p.vz * dt * 0.06;
          if (p.z < 50) {
            p.z = 950;
            p.x = (Math.random() - 0.5) * 2200;
            p.y = (Math.random() - 0.5) * 1400;
          }
        }
        const { sx, sy, s } = project(p.x, p.y, p.z);
        if (sx < -50 || sx > w + 50 || sy < -50 || sy > h + 50) continue;
        const r = Math.max(0.6, 1.9 * s * 0.02);
        const a = Math.min(0.65, s * 0.012);
        const c = PARTICLE_COLORS[p.hue];
        const glow = ctx.createRadialGradient(sx, sy, 0, sx, sy, r * 7);
        glow.addColorStop(0, `rgba(${c},${a})`);
        glow.addColorStop(1, `rgba(${c},0)`);
        ctx.fillStyle = glow;
        ctx.beginPath();
        ctx.arc(sx, sy, r * 7, 0, Math.PI * 2);
        ctx.fill();
        ctx.fillStyle = `rgba(${c},${Math.min(0.95, a * 2.2)})`;
        ctx.beginPath();
        ctx.arc(sx, sy, r, 0, Math.PI * 2);
        ctx.fill();
      }
    };

    const drawStreaks = (dt: number) => {
      if (!reduced) spawnStreak();
      for (let i = streaks.length - 1; i >= 0; i--) {
        const s = streaks[i];
        if (!reduced) {
          s.y += s.speed * dt * 0.16;
          s.life -= dt * 0.00022;
        }
        const grad = ctx.createLinearGradient(s.x, s.y - s.len, s.x, s.y);
        grad.addColorStop(0, "rgba(0,224,255,0)");
        grad.addColorStop(1, `rgba(0,224,255,${0.34 * Math.max(s.life, 0)})`);
        ctx.fillStyle = grad;
        ctx.fillRect(s.x - 1, s.y - s.len, 2, s.len);
        if (s.y - s.len > h + 60 || s.life <= 0) streaks.splice(i, 1);
      }
    };

    let last = performance.now();
    const frame = (now: number) => {
      const dt = Math.min(now - last, 64);
      last = now;
      t += dt / 1000;

      ctx.clearRect(0, 0, w, h);

      // deep-space glow wash
      const wash = ctx.createRadialGradient(w * 0.5, h * 0.32, 0, w * 0.5, h * 0.32, Math.max(w, h) * 0.75);
      wash.addColorStop(0, "rgba(10, 26, 44, 0.55)");
      wash.addColorStop(1, "rgba(6, 9, 15, 0)");
      ctx.fillStyle = wash;
      ctx.fillRect(0, 0, w, h);

      drawGrid(dt);
      drawParticles(dt);
      drawStreaks(dt);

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
