/** NetworkHero — an animated 3D network graph: four bank hubs connected to
 *  account nodes over a slowly rotating shell, with data packets travelling
 *  along ring edges. Pure canvas with perspective projection. Decorative. */
import { useEffect, useRef } from "react";

interface Node3 {
  x: number;
  y: number;
  z: number;
  bank: string;
  big: boolean;
}

interface Edge {
  a: number;
  b: number;
  hot: boolean;
  phase: number;
}

const BANK_COLORS: Record<string, string> = {
  A: "#2F6FB0",
  B: "#7A5BB5",
  C: "#1F8A8A",
  D: "#B5833A",
};

export default function NetworkHero() {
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
      const rect = canvas.getBoundingClientRect();
      w = rect.width || 520;
      h = rect.height || 360;
      canvas.width = w * dpr;
      canvas.height = h * dpr;
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    };
    resize();
    window.addEventListener("resize", resize);

    // 4 bank hubs + 26 account nodes on a jittered shell
    const nodes: Node3[] = [];
    const banks = ["A", "B", "C", "D"];
    banks.forEach((bank, i) => {
      const th = (i / 4) * Math.PI * 2 + 0.5;
      const ph = i % 2 === 0 ? 0.55 : -0.55;
      nodes.push({
        x: Math.cos(th) * Math.cos(ph) * 190,
        y: Math.sin(ph) * 150,
        z: Math.sin(th) * Math.cos(ph) * 190,
        bank,
        big: true,
      });
    });
    for (let i = 0; i < 26; i++) {
      const bank = banks[i % 4];
      const th = Math.random() * Math.PI * 2;
      const ph = (Math.random() - 0.5) * 1.7;
      const r = 150 + Math.random() * 110;
      nodes.push({
        x: Math.cos(th) * Math.cos(ph) * r,
        y: Math.sin(ph) * r * 0.85,
        z: Math.sin(th) * Math.cos(ph) * r,
        bank,
        big: false,
      });
    }

    const edges: Edge[] = [];
    for (let i = 4; i < nodes.length; i++) {
      const hub = 4 + ((i - 4) % 4); // home bank hub index-ish
      edges.push({ a: i, b: (i - 4) % 4, phase: Math.random() * Math.PI * 2, hot: false });
      if (Math.random() < 0.5) {
        edges.push({ a: i, b: hub, phase: Math.random() * Math.PI * 2, hot: false });
      }
      if (Math.random() < 0.28) {
        edges.push({
          a: i,
          b: 4 + Math.floor(Math.random() * (nodes.length - 4)),
          phase: Math.random() * Math.PI * 2,
          hot: false,
        });
      }
    }
    // a highlighted cross-bank mule ring
    const ringIdx = [5, 10, 15, 20];
    for (let k = 0; k < ringIdx.length; k++) {
      edges.push({ a: ringIdx[k], b: ringIdx[(k + 1) % ringIdx.length], phase: k * 1.3, hot: true });
    }

    const project = (n: Node3, yaw: number, pitch: number) => {
      const cx = Math.cos(yaw), sx = Math.sin(yaw);
      const x1 = n.x * cx - n.z * sx;
      const z1 = n.x * sx + n.z * cx;
      const cy = Math.cos(pitch), sy = Math.sin(pitch);
      const y1 = n.y * cy - z1 * sy;
      const z2 = n.y * sy + z1 * cy;
      const f = 520;
      const s = f / Math.max(z2 + 520, 120);
      return { sx: w / 2 + x1 * s, sy: h / 2 + y1 * s, s, z: z2 };
    };

    const frame = () => {
      if (!reduced) t += 0.0026;
      const yaw = t;
      const pitch = 0.32 + Math.sin(t * 0.7) * 0.07;
      ctx.clearRect(0, 0, w, h);

      const pts = nodes.map((n) => project(n, yaw, pitch));

      // edges
      for (const e of edges) {
        const pa = pts[e.a];
        const pb = pts[e.b];
        const depth = (pa.z + pb.z) / 2;
        const alpha = Math.max(0.06, 0.3 - depth / 2600);
        ctx.strokeStyle = e.hot ? `rgba(200,50,63,${alpha + 0.25})` : `rgba(90,107,133,${alpha})`;
        ctx.lineWidth = e.hot ? 1.4 : 0.8;
        ctx.beginPath();
        ctx.moveTo(pa.sx, pa.sy);
        ctx.lineTo(pb.sx, pb.sy);
        ctx.stroke();

        // travelling packets
        const speed = e.hot ? 0.00035 : 0.00022;
        const u = ((performance.now() * speed + e.phase) % 1);
        const px = pa.sx + (pb.sx - pa.sx) * u;
        const py = pa.sy + (pb.sy - pa.sy) * u;
        ctx.fillStyle = e.hot ? "rgba(200,50,63,0.85)" : "rgba(47,111,176,0.55)";
        ctx.beginPath();
        ctx.arc(px, py, e.hot ? 2.2 : 1.5, 0, Math.PI * 2);
        ctx.fill();
      }

      // nodes (painter order by depth)
      nodes
        .map((n, i) => ({ n, p: pts[i] }))
        .sort((a, b) => b.p.z - a.p.z)
        .forEach(({ n, p }) => {
          const color = BANK_COLORS[n.bank] ?? "#5A6B85";
          const r = (n.big ? 7 : 2.6) * p.s * 1.6;
          const glow = ctx.createRadialGradient(p.sx, p.sy, 0, p.sx, p.sy, r * 3.2);
          glow.addColorStop(0, `${color}55`);
          glow.addColorStop(1, `${color}00`);
          ctx.fillStyle = glow;
          ctx.beginPath();
          ctx.arc(p.sx, p.sy, r * 3.2, 0, Math.PI * 2);
          ctx.fill();
          ctx.fillStyle = color;
          ctx.beginPath();
          ctx.arc(p.sx, p.sy, r, 0, Math.PI * 2);
          ctx.fill();
          if (n.big) {
            ctx.strokeStyle = "#FFFFFF";
            ctx.lineWidth = 1.4;
            ctx.stroke();
          }
        });

      if (!reduced) raf = requestAnimationFrame(frame);
    };
    raf = requestAnimationFrame(frame);

    return () => {
      cancelAnimationFrame(raf);
      window.removeEventListener("resize", resize);
    };
  }, []);

  return (
    <canvas
      ref={canvasRef}
      style={{ width: "100%", height: "100%", display: "block" }}
      aria-hidden
      data-testid="network-hero"
    />
  );
}
