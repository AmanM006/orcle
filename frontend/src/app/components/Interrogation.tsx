'use client';
import React, { useRef, useState } from 'react';
import { MessageSquare, Sparkles, Zap, Image as ImageIcon, FileText } from 'lucide-react';

const API = typeof window !== 'undefined' && window.location.hostname !== 'localhost' 
  ? '/api' 
  : (process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8081');
const PRESETS = [
  'Why did the agent make this bad decision?',
  'Which input triggered the failure?',
  'How could this have been prevented?',
  'What pattern in the data caused this?',
];

interface Props {
  sessionId: string | null;
  selected: number;
  phase: 'idle' | 'live' | 'review';
  onHighlight: (ts: number[]) => void;
  onDone: (text: string) => void;
  onBlueteam: (sid: string, summary: string) => void;
  externalQuery?: { text: string; ts: number } | null;
}

export default function Interrogation({ sessionId, selected, phase, onHighlight, onDone, onBlueteam, externalQuery }: Props) {
  const [q, setQ] = useState('');
  const [streaming, setStr] = useState(false);
  const [text, setText] = useState('');
  const [meta, setMeta] = useState<{ frames?: number; tokens?: number; confidence?: number } | null>(null);
  const [view, setView] = useState<'text' | 'vision'>('text');
  const [hasVision, setHasVision] = useState(false);
  const ref = useRef<HTMLDivElement>(null);

  React.useEffect(() => {
    if (externalQuery) {
      setQ(externalQuery.text);
      ask(externalQuery.text);
    }
  }, [externalQuery]);

  const enabled = !!sessionId && phase === 'review' && !streaming;

  const ask = async (question: string) => {
    if (!sessionId || !question.trim() || !enabled) return;
    setText(''); setStr(true); setMeta(null); setHasVision(false);
    const full = { v: '' };
    try {
      const resp = await fetch(`${API}/interrogate`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ session_id: sessionId, timestamp: selected, question }),
      });
      if (!resp.body) return;
      const reader = resp.body.getReader();
      const dec = new TextDecoder();
      let buf = '';
      while (true) {
        const { value, done } = await reader.read();
        if (done) break;
        buf += dec.decode(value, { stream: true });
        const lines = buf.split('\n'); buf = lines.pop() || '';
        for (const line of lines) {
          if (!line.startsWith('data: ')) continue;
          try {
            const ev = JSON.parse(line.slice(6));
            if (ev.type === 'forensic_stream' && ev.content) {
              if (ev.metadata?.phase === 'vision_init') setHasVision(true);
              full.v += ev.content;
              setText(p => p + ev.content);
              const ts: number[] = ev.metadata?.timestamps_mentioned || [];
              if (ts.length) onHighlight(ts);
              if (ref.current) ref.current.scrollTop = ref.current.scrollHeight;
            } else if (ev.type === 'complete') {
              setMeta({ frames: ev.metadata?.frames_analyzed, tokens: ev.metadata?.tokens_estimated, confidence: ev.metadata?.confidence });
              onDone(full.v);
            }
          } catch { /* skip */ }
        }
      }
    } catch { setText(p => p + '\n\n[Error — check backend connection]'); }
    finally { setStr(false); }
  };

  return (
    <div style={{ display: 'flex', flexDirection: 'column', height: '100%', background: 'var(--surface)' }}>
      {/* Header */}
      <div style={{ padding: '12px 16px', borderBottom: '1px solid var(--border)', flexShrink: 0, display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start' }}>
        <div>
          <div style={{ display: 'flex', alignItems: 'center', gap: 8, marginBottom: 2 }}>
            <MessageSquare size={14} color="var(--purple)" />
            <span style={{ fontWeight: 600, fontSize: 13, color: 'var(--text)' }}>Ask Gemini</span>
          </div>
          <div style={{ fontSize: 11, color: 'var(--text3)' }}>
            {phase === 'review' ? `Investigating moment at T+${selected.toFixed(1)}s` : phase === 'live' ? 'Available after run completes' : 'Run a scenario first'}
          </div>
        </div>
        <div style={{ display: 'flex', alignItems: 'center', gap: 6, background: 'rgba(168,85,247,0.1)', border: '1px solid rgba(168,85,247,0.2)', padding: '4px 8px', borderRadius: 6 }}>
          <Sparkles size={12} color="var(--purple)" />
          <span style={{ fontSize: 10, fontWeight: 600, color: 'var(--purple)' }}>Gemini 2.5 Pro</span>
        </div>
      </div>

      {/* Tabs */}
      <div style={{ display: 'flex', borderBottom: '1px solid var(--border)', background: 'var(--surface2)' }}>
        <button onClick={() => setView('text')} style={{ flex: 1, display: 'flex', alignItems: 'center', justifyContent: 'center', gap: 6, padding: '10px', fontSize: 11, fontWeight: 600, color: view === 'text' ? 'var(--purple)' : 'var(--text3)', borderBottom: `2px solid ${view === 'text' ? 'var(--purple)' : 'transparent'}`, cursor: 'pointer', transition: 'all 0.2s' }}>
          <FileText size={12} /> LOG ANALYSIS
        </button>
        <button onClick={() => setView('vision')} style={{ flex: 1, display: 'flex', alignItems: 'center', justifyContent: 'center', gap: 6, padding: '10px', fontSize: 11, fontWeight: 600, color: view === 'vision' ? 'var(--purple)' : 'var(--text3)', borderBottom: `2px solid ${view === 'vision' ? 'var(--purple)' : 'transparent'}`, cursor: 'pointer', transition: 'all 0.2s', opacity: hasVision ? 1 : 0.4 }}>
          <ImageIcon size={12} /> VISUAL EVIDENCE {hasVision && <div style={{ width: 6, height: 6, borderRadius: '50%', background: 'var(--purple)' }} />}
        </button>
      </div>

      {/* Presets */}
      <div style={{ padding: '12px 16px', borderBottom: '1px solid var(--border)', flexShrink: 0 }}>
        <div style={{ fontSize: 11, fontWeight: 600, color: 'var(--text3)', textTransform: 'uppercase', letterSpacing: '0.06em', marginBottom: 8 }}>Quick questions</div>
        <div style={{ display: 'flex', flexDirection: 'column', gap: 4 }}>
          {PRESETS.map((preset, i) => (
            <button key={i} id={`preset-q-${i}`}
              onClick={() => { setQ(preset); ask(preset); }}
              disabled={!enabled}
              style={{ textAlign: 'left', padding: '8px 12px', borderRadius: 6, background: 'var(--bg)', border: '1px solid var(--border)', color: enabled ? 'var(--text2)' : 'var(--text3)', fontSize: 12, cursor: enabled ? 'pointer' : 'not-allowed', opacity: enabled ? 1 : 0.5, transition: 'border-color 0.1s, color 0.1s' }}
              onMouseEnter={e => { if (enabled) { (e.currentTarget as HTMLElement).style.borderColor = 'var(--border2)'; (e.currentTarget as HTMLElement).style.color = 'var(--text)'; } }}
              onMouseLeave={e => { (e.currentTarget as HTMLElement).style.borderColor = 'var(--border)'; (e.currentTarget as HTMLElement).style.color = enabled ? 'var(--text2)' : 'var(--text3)'; }}
            >
              {preset}
            </button>
          ))}
        </div>
      </div>

      {/* Custom input */}
      <div style={{ padding: '12px 16px', borderBottom: '1px solid var(--border)', flexShrink: 0 }}>
        <textarea id="forensic-question-input" value={q} onChange={e => setQ(e.target.value)}
          onKeyDown={e => { if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); ask(q); } }}
          placeholder="Ask anything about this session…"
          disabled={!enabled}
          rows={2}
          style={{ width: '100%', background: 'var(--bg)', border: '1px solid var(--border)', borderRadius: 6, padding: '8px 12px', color: 'var(--text)', fontSize: 12, fontFamily: 'Inter, sans-serif', resize: 'none', outline: 'none', opacity: enabled ? 1 : 0.5 }}
        />
        <button id="ask-gemini-btn" onClick={() => ask(q)}
          disabled={!enabled || !q.trim()}
          style={{ marginTop: 8, width: '100%', display: 'flex', alignItems: 'center', justifyContent: 'center', gap: 6, padding: '9px', borderRadius: 6, background: enabled && q.trim() ? 'rgba(139,92,246,0.12)' : 'var(--bg)', border: `1px solid ${enabled && q.trim() ? 'rgba(139,92,246,0.35)' : 'var(--border)'}`, color: enabled && q.trim() ? 'var(--purple)' : 'var(--text3)', fontSize: 12, fontWeight: 600, cursor: enabled && q.trim() ? 'pointer' : 'not-allowed' }}>
          <Sparkles size={13} />
          {streaming ? 'Analyzing…' : 'Ask Gemini'}
        </button>
      </div>

      {/* Response Area */}
      <div ref={ref} style={{ flex: 1, overflowY: 'auto', padding: '12px 16px' }}>
        {view === 'vision' ? (
          <div style={{ height: '100%', display: 'flex', flexDirection: 'column', gap: 12 }}>
            <div style={{ fontSize: 12, fontWeight: 600, color: 'var(--text2)', display: 'flex', alignItems: 'center', gap: 6 }}>
              <Sparkles size={13} color="var(--purple)" /> Viewport Snapshot at T+{selected.toFixed(1)}s
            </div>
            {sessionId ? (
              <div style={{ position: 'relative', borderRadius: 8, overflow: 'hidden', border: '1px solid var(--border2)', background: 'var(--bg)' }}>
                <img 
                  src={`${API}/snapshots/${sessionId}.png`} 
                  alt="Visual Evidence" 
                  style={{ width: '100%', display: 'block' }}
                  onError={(e) => {
                    (e.currentTarget as HTMLImageElement).style.display = 'none';
                    if (e.currentTarget.parentElement) {
                       const placeholder = document.createElement('div');
                       placeholder.style.padding = '40px 20px';
                       placeholder.style.textAlign = 'center';
                       placeholder.style.color = 'var(--text3)';
                       placeholder.innerHTML = '<p>Snapshot pending or unavailable for this session.</p>';
                       e.currentTarget.parentElement.appendChild(placeholder);
                    }
                  }}
                />
                {hasVision && (
                  <div style={{ position: 'absolute', top: 12, right: 12, padding: '4px 8px', background: 'rgba(9,9,11,0.8)', border: '1px solid var(--purple)', borderRadius: 4, fontSize: 10, color: 'var(--purple)', fontWeight: 600, backdropFilter: 'blur(4px)' }}>
                    GEMINI VISION ACTIVE
                  </div>
                )}
              </div>
            ) : (
              <div style={{ flex: 1, display: 'flex', flexDirection: 'column', alignItems: 'center', justifyContent: 'center', gap: 12, color: 'var(--text3)', border: '1px dashed var(--border)', borderRadius: 8 }}>
                <ImageIcon size={32} strokeWidth={1} />
                <p style={{ fontSize: 11, textAlign: 'center' }}>No active session.<br />Run a scenario to capture visual evidence.</p>
              </div>
            )}
            <p style={{ fontSize: 11, color: 'var(--text3)', lineHeight: 1.6 }}>
              Gemini 1.5 Pro performs multimodal reasoning across text logs and visual snapshots to identify UI-level vulnerabilities and data poisoning attacks.
            </p>
          </div>
        ) : (
          text ? (
            <div>
              {streaming && (
                <div style={{ display: 'flex', alignItems: 'center', gap: 6, marginBottom: 10, fontSize: 11, color: 'var(--purple)' }}>
                  <Sparkles size={11} className="anim-spin" /> Gemini is analyzing {hasVision ? 'multimodal ' : ''}session context…
                </div>
              )}
              <pre className="mono" style={{ fontSize: 11, lineHeight: 1.7, whiteSpace: 'pre-wrap', color: 'var(--text2)', wordBreak: 'break-word' }}>
                {text}{streaming && <span className="blink">▋</span>}
              </pre>
              {!streaming && meta && (
                <div style={{ marginTop: 16, padding: '12px', background: 'var(--bg)', border: '1px solid var(--border)', borderRadius: 8 }}>
                  <div style={{ fontSize: 12, fontWeight: 600, color: 'var(--text)', marginBottom: 6 }}>Analysis complete</div>
                  <div style={{ fontSize: 11, color: 'var(--text3)', marginBottom: 10 }}>
                    {meta.frames} frames analyzed · ~{meta.tokens?.toLocaleString()} tokens
                    {hasVision && <span style={{ color: 'var(--purple)', marginLeft: 8 }}>· Vision Snapshot included</span>}
                    {meta.confidence && <span style={{ color: 'var(--green)', marginLeft: 8, fontWeight: 500 }}>{meta.confidence}% confidence</span>}
                  </div>
                  <button id="request-blueteam-btn"
                    onClick={() => sessionId && onBlueteam(sessionId, text)}
                    style={{ width: '100%', display: 'flex', alignItems: 'center', justifyContent: 'center', gap: 6, padding: '8px', background: 'rgba(34,197,94,0.08)', border: '1px solid rgba(34,197,94,0.25)', borderRadius: 6, color: 'var(--green)', fontSize: 12, fontWeight: 500, cursor: 'pointer' }}>
                    <Zap size={13} /> Generate Policy Fix
                  </button>
                </div>
              )}
            </div>
          ) : (
            <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'center', justifyContent: 'center', height: '100%', gap: 10, color: 'var(--text3)' }}>
              <MessageSquare size={28} strokeWidth={1.2} />
              <p style={{ fontSize: 12, textAlign: 'center', lineHeight: 1.7, maxWidth: 220 }}>
                {phase === 'review' ? 'Select a quick question or type your own to interrogate this session with Gemini' : 'Interrogation becomes available after the run completes'}
              </p>
            </div>
          )
        )}
      </div>
    </div>
  );
}
