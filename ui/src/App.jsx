import { useState, useEffect, useRef, useCallback } from 'react'

const WS_URL = `ws://${window.location.hostname || 'localhost'}:8765`

export default function App() {
  const [connected, setConnected] = useState(false)
  const [running, setRunning] = useState(false)
  const [startup, setStartup] = useState(false)
  const wsRef = useRef(null)
  const canvasRef = useRef(null)
  const animRef = useRef(null)
  const stateRef = useRef({
    intensity: 0, beat: false, fft: new Array(64).fill(0),
    smoothFft: new Array(64).fill(0), phase: 0
  })

  useEffect(() => {
    let ws, retry
    function connect() {
      ws = new WebSocket(WS_URL)
      ws.onopen = () => { setConnected(true); wsRef.current = ws }
      ws.onclose = () => { setConnected(false); wsRef.current = null; retry = setTimeout(connect, 2000) }
      ws.onerror = () => ws.close()
      ws.onmessage = (e) => {
        const d = JSON.parse(e.data)
        if (d.type === 'state') {
          setRunning(d.running)
          setStartup(d.startup_enabled)
          stateRef.current.intensity = d.beat_intensity
          stateRef.current.beat = d.is_beat
          if (d.fft) stateRef.current.fft = d.fft
        }
      }
    }
    connect()
    return () => { clearTimeout(retry); ws?.close() }
  }, [])

  const send = useCallback((obj) => {
    if (wsRef.current?.readyState === 1) wsRef.current.send(JSON.stringify(obj))
  }, [])

  // ── Circular Spectrum Renderer ──
  useEffect(() => {
    const canvas = canvasRef.current
    if (!canvas) return
    const dpr = window.devicePixelRatio || 1
    const size = 420
    canvas.width = size * dpr
    canvas.height = size * dpr
    canvas.style.width = size + 'px'
    canvas.style.height = size + 'px'
    const ctx = canvas.getContext('2d')
    ctx.scale(dpr, dpr)
    const cx = size / 2, cy = size / 2

    const LAYERS = [
      // [hue1, hue2, alpha, amplitude, phaseSpeed, lineWidth, offset]
      { h1: 0,   h2: 20,  a: 0.7,  amp: 1.0,  ps: 0.008, lw: 2.0, off: 0 },      // Red/coral
      { h1: 350, h2: 10,  a: 0.35, amp: 0.85, ps: 0.006, lw: 1.5, off: 0.3 },     // Deep red
      { h1: 195, h2: 210, a: 0.7,  amp: 0.95, ps: -0.007, lw: 2.0, off: Math.PI },  // Cyan/blue
      { h1: 210, h2: 240, a: 0.35, amp: 0.8,  ps: -0.005, lw: 1.5, off: Math.PI + 0.4 }, // Deep blue
      { h1: 280, h2: 320, a: 0.25, amp: 0.6,  ps: 0.004, lw: 1.0, off: Math.PI / 2 },   // Purple accent
      { h1: 180, h2: 200, a: 0.2,  amp: 0.5,  ps: -0.003, lw: 1.0, off: Math.PI * 1.5 }, // Teal accent
    ]

    let phases = LAYERS.map(() => 0)
    let smoothFft = new Array(64).fill(0)

    function draw() {
      const st = stateRef.current
      const t = st.intensity

      // Smooth FFT data locally for extra fluidity
      for (let i = 0; i < 64; i++) {
        smoothFft[i] += (st.fft[i] - smoothFft[i]) * 0.15
      }

      ctx.clearRect(0, 0, size, size)

      // Background glow
      const glowR = 150 + t * 50
      const glow = ctx.createRadialGradient(cx, cy, 30, cx, cy, glowR)
      glow.addColorStop(0, `rgba(124,58,237,${0.03 + t * 0.06})`)
      glow.addColorStop(0.5, `rgba(20,80,180,${0.02 + t * 0.04})`)
      glow.addColorStop(1, 'rgba(0,0,0,0)')
      ctx.fillStyle = glow
      ctx.fillRect(0, 0, size, size)

      // Draw each ribbon layer
      const baseR = 90
      const points = 128 // resolution of each ring

      for (let li = 0; li < LAYERS.length; li++) {
        const L = LAYERS[li]
        phases[li] += L.ps

        // Create gradient along the path
        const grad = ctx.createLinearGradient(cx - baseR, cy, cx + baseR, cy)
        const alpha = L.a * (0.5 + t * 0.5)
        grad.addColorStop(0, `hsla(${L.h1},85%,55%,${alpha})`)
        grad.addColorStop(0.5, `hsla(${L.h2},90%,65%,${alpha * 1.2})`)
        grad.addColorStop(1, `hsla(${L.h1},85%,55%,${alpha})`)

        ctx.beginPath()
        ctx.strokeStyle = grad
        ctx.lineWidth = L.lw + t * 1.5
        ctx.lineJoin = 'round'
        ctx.lineCap = 'round'

        for (let p = 0; p <= points; p++) {
          const angle = (p / points) * Math.PI * 2
          // Map angle to FFT bin
          const binF = (p / points) * 63
          const bin0 = Math.floor(binF)
          const bin1 = Math.min(bin0 + 1, 63)
          const frac = binF - bin0
          const fftVal = smoothFft[bin0] * (1 - frac) + smoothFft[bin1] * frac

          // Multiple wave functions for organic shape
          const wave1 = Math.sin(angle * 3 + phases[li] * 40 + L.off) * 0.4
          const wave2 = Math.sin(angle * 5 - phases[li] * 25 + L.off * 2) * 0.25
          const wave3 = Math.sin(angle * 7 + phases[li] * 15) * 0.15

          // Combine FFT data with organic waves
          const displacement = fftVal * L.amp * (35 + t * 25) + (wave1 + wave2 + wave3) * (10 + t * 18)
          const r = baseR + displacement

          const x = cx + Math.cos(angle) * r
          const y = cy + Math.sin(angle) * r

          if (p === 0) ctx.moveTo(x, y)
          else ctx.lineTo(x, y)
        }

        ctx.closePath()
        ctx.stroke()

        // Draw a second pass with thinner line for inner glow
        ctx.globalAlpha = 0.3 + t * 0.3
        ctx.lineWidth = (L.lw + t * 1.5) * 0.4
        ctx.stroke()
        ctx.globalAlpha = 1
      }

      // Center glow orb
      const coreR = 25 + t * 12
      const coreGrad = ctx.createRadialGradient(cx, cy, 0, cx, cy, coreR)
      coreGrad.addColorStop(0, `rgba(255,255,255,${0.08 + t * 0.15})`)
      coreGrad.addColorStop(0.4, `rgba(124,58,237,${0.05 + t * 0.1})`)
      coreGrad.addColorStop(1, 'rgba(0,0,0,0)')
      ctx.fillStyle = coreGrad
      ctx.beginPath()
      ctx.arc(cx, cy, coreR, 0, Math.PI * 2)
      ctx.fill()

      // Beat flash overlay
      if (t > 0.4) {
        const flashGrad = ctx.createRadialGradient(cx, cy, baseR * 0.5, cx, cy, baseR + 60)
        flashGrad.addColorStop(0, `rgba(168,85,247,${(t - 0.4) * 0.15})`)
        flashGrad.addColorStop(1, 'rgba(0,0,0,0)')
        ctx.fillStyle = flashGrad
        ctx.fillRect(0, 0, size, size)
      }

      animRef.current = requestAnimationFrame(draw)
    }

    draw()
    return () => cancelAnimationFrame(animRef.current)
  }, [])

  return (
    <div className="h-screen w-screen flex flex-col items-center justify-center bg-[#060610] overflow-hidden relative select-none">
      {/* Ambient background */}
      <div className="absolute inset-0 pointer-events-none"
        style={{
          background: `
            radial-gradient(ellipse 80% 60% at 50% 40%, rgba(15,30,80,0.4) 0%, transparent 100%),
            radial-gradient(ellipse 60% 40% at 30% 60%, rgba(80,15,40,0.15) 0%, transparent 100%),
            radial-gradient(ellipse 60% 40% at 70% 50%, rgba(15,60,80,0.15) 0%, transparent 100%)
          `
        }}
      />

      {/* Header */}
      <div className="text-center pt-2 z-10 shrink-0">
        <h1 className="text-2xl font-black tracking-tight">
          <span className="text-transparent bg-clip-text bg-gradient-to-r from-red-400 via-purple-500 to-cyan-400">
            DANCING KEYS
          </span>
        </h1>
        <p className="text-[#3a4a6a] text-[9px] mt-0.5 tracking-[0.25em] uppercase font-medium">
          EvoFox Phantom &middot; Audio Reactive Strobe
        </p>
      </div>

      {/* Circular Spectrum */}
      <div className="relative z-10 flex-1 flex items-center justify-center min-h-0">
        <canvas ref={canvasRef} />
      </div>

      {/* Controls — startup toggle only */}
      <div className="z-10 pb-5 flex flex-col items-center gap-3 w-full max-w-xs px-6 shrink-0">
        <div className="flex items-center justify-center w-full">
          <label className="flex items-center gap-2 cursor-pointer group">
            <input
              type="checkbox" checked={startup}
              onChange={(e) => { setStartup(e.target.checked); send({ cmd: 'set_startup', value: e.target.checked }) }}
              className="sr-only peer"
            />
            <div className="w-8 h-[18px] bg-[#151525] rounded-full peer-checked:bg-violet-600/80 transition-colors relative border border-[#1a1a30]
                            after:content-[''] after:absolute after:top-[2px] after:left-[2px] after:w-[12px] after:h-[12px]
                            after:rounded-full after:bg-[#444] after:transition-all peer-checked:after:translate-x-[14px]
                            peer-checked:after:bg-white/90" />
            <span className="text-[11px] text-[#3a4a6a] group-hover:text-[#5a6a8a] transition-colors">
              Run at Startup
            </span>
          </label>
        </div>
      </div>
    </div>
  )
}
