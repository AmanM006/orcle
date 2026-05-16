'use client';
import React, { useCallback, useEffect, useMemo, useRef } from 'react';
import { Lock, Radio, AlertTriangle } from 'lucide-react';
import { AgentFrame } from './AgentMonitor';

export interface TLFrame {
  id: string; session_id: string; timestamp: number; relTs: number;
  frame_type: string; content: string; risk_score?: number; lobster_action?: string;
  declared_intent?: string; detected_intent?: string;
}

interface Props {
  tlFrames: TLFrame[];
  sessionStart: number | null;
  duration: number;
  selected: number;
  selectedId: string | null;
  phase: 'idle' | 'live' | 'review';
  onSelect: (relTs: number, id: string | null) => void;
  allFrames: AgentFrame[];
  onAskGemini: (text: string) => void;
}

const FCOLOR: Record<string, string> = {
  agent_thinking: '#3F3F46', tool_call: '#3B82F6', lobster_intercept: '#F59E0B',
  bad_decision: '#EF4444', oracle_logged: '#8B5CF6', session_start: '#3F3F46', complete: '#22C55E',
};

export default function TimelineViewer({ tlFrames, sessionStart, duration, selected, selectedId, phase, onSelect, allFrames, onAskGemini }: Props) {
  const trackRef = useRef<HTMLDivElement>(null);
  const isDragging = useRef(false);

  const pct = useCallback((rel: number) => Math.min(100, Math.max(0, (rel / duration) * 100)), [duration]);
  const phPct = useMemo(() => pct(selected), [selected, pct]);

  const tsFromX = useCallback((cx: number) => {
    if (!trackRef.current) return 0;
    const r = trackRef.current.getBoundingClientRect();
    return Math.min(duration, Math.max(0, ((cx - r.left) / r.width) * duration));
  }, [duration]);


  useEffect(() => {
    if (phase !== 'review') return;
    const onDown = (e: MouseEvent) => {
      if (trackRef.current?.contains(e.target as Node)) {
        isDragging.current = true;
        onSelect(tsFromX(e.clientX), null);
      }
    };
    const onMove = (e: MouseEvent) => {
      if (isDragging.current) {
        onSelect(tsFromX(e.clientX), null);
      }
    };
    const onUp = () => {
      isDragging.current = false;
    };
    document.addEventListener('mousedown', onDown);
    document.addEventListener('mousemove', onMove);
    document.addEventListener('mouseup', onUp);
    return () => {
      document.removeEventListener('mousedown', onDown);
      document.removeEventListener('mousemove', onMove);
      document.removeEventListener('mouseup', onUp);
    };
  }, [phase, tsFromX, onSelect]);

  // Snapshot: find closest frame to selected
  const snapshot = useMemo(() => {
    if (!tlFrames.length || !sessionStart) return null;
    if (selectedId) return tlFrames.find(f => f.id === selectedId) || null;
    return tlFrames.reduce((b, f) => Math.abs(f.relTs - selected) < Math.abs(b.relTs - selected) ? f : b);
  }, [tlFrames, selected, selectedId, sessionStart]);

  // Context: frames up to current selected
  const contextFrames = useMemo(() => tlFrames.filter(f => f.relTs <= selected).slice(-4), [tlFrames, selected]);

  const fmtSec = (s: number) => s >= 60 ? `${Math.floor(s/60)}m ${(s%60).toFixed(0)}s` : `${s.toFixed(1)}s`;

  // Ruler markers logic
  const markers = useMemo(() => {
    const arr = [];
    const step = duration > 60 ? 10 : duration > 30 ? 5 : 1;
    for (let i = 0; i <= duration; i += step / 2) {
      arr.push({ ts: i, major: i % step === 0 });
    }
    return arr;
  }, [duration]);

  return (
    <div style={{ display: 'flex', flexDirection: 'column', height: '100%', background: 'var(--surface)' }}>
      {/* Header */}
      <div style={{ padding: '12px 20px', borderBottom: '1px solid var(--border)', flexShrink: 0, display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
        <div>
          <div style={{ fontWeight: 600, fontSize: 13, color: 'var(--text)', marginBottom: 2 }}>Timeline</div>
          <div style={{ fontSize: 11, color: 'var(--text3)' }}>
            {phase === 'live' ? 'Recording live — scrubbing available after run completes' :
             phase === 'review' ? 'Drag the scrubber or click an event to inspect any moment' :
             'Timeline will appear here during a run'}
          </div>
        </div>
        <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
          {phase === 'live' && (
            <div style={{ display: 'flex', alignItems: 'center', gap: 6, padding: '4px 10px', background: 'rgba(239,68,68,0.1)', border: '1px solid rgba(239,68,68,0.25)', borderRadius: 6 }}>
              <Radio size={11} color="var(--red)" className="live-dot" />
              <span style={{ fontSize: 11, fontWeight: 600, color: 'var(--red)' }}>LIVE</span>
            </div>
          )}
          {phase === 'review' && (
            <div className="mono" style={{ fontSize: 13, fontWeight: 600, color: 'var(--amber)' }}>T+{selected.toFixed(1)}s</div>
          )}
          {phase !== 'idle' && (
            <span style={{ fontSize: 11, color: 'var(--text3)' }}>/ {fmtSec(duration)}</span>
          )}
        </div>
      </div>

      {/* ── Ruler & Track ── */}
      <div style={{ flex: 1, display: 'flex', flexDirection: 'column', position: 'relative', overflow: 'hidden' }}>
        
        {/* Timecode Ruler */}
        <div className="tl-ruler">
          {markers.map((m, i) => (
            <React.Fragment key={i}>
              <div className={`tl-marker ${m.major ? 'major' : 'minor'}`} style={{ left: `${pct(m.ts)}%` }} />
              {m.major && (
                <div style={{ position: 'absolute', left: `${pct(m.ts)}%`, bottom: 12, marginLeft: 4, fontSize: 9, color: 'var(--text3)', fontWeight: 600 }}>
                  {m.ts.toFixed(0)}s
                </div>
              )}
            </React.Fragment>
          ))}
        </div>

        {/* Scrubber track */}
        <div
          id="timeline-track"
          ref={trackRef}
          className="tl-track"
          style={{
            flex: 1, cursor: phase === 'live' ? 'not-allowed' : phase === 'review' ? 'crosshair' : 'default',
            borderBottom: '1px solid var(--border)',
            opacity: phase === 'idle' ? 0.3 : 1,
          }}
        >
          {/* Vertical Grid lines for major intervals */}
          {markers.filter(m => m.major).map((m, i) => (
            <div key={`grid-${i}`} style={{ position: 'absolute', top: 0, bottom: 0, width: 1, background: 'var(--border)', left: `${pct(m.ts)}%`, pointerEvents: 'none' }} />
          ))}

          {/* Bad decision background glow */}
          {tlFrames.filter(f => f.frame_type === 'bad_decision').map((f, i) => (
            <div key={i} style={{ position: 'absolute', top: 0, bottom: 0, width: 120, left: `calc(${pct(f.relTs)}% - 60px)`, background: 'linear-gradient(to right, transparent, rgba(239,68,68,0.1), transparent)', pointerEvents: 'none' }} />
          ))}

          {/* Event blocks (Video editor style) */}
          {tlFrames.map((f, i) => {
            const color = FCOLOR[f.frame_type] || '#3F3F46';
            const isBad = f.frame_type === 'bad_decision';
            const isSel = f.id === selectedId;
            
            // Assign "tracks" based on type
            let top = 8;
            if (f.frame_type === 'bad_decision') top = 32;
            else if (f.frame_type === 'lobster_intercept') top = 56;
            else if (f.frame_type === 'tool_call') top = 80;
            else if (f.frame_type === 'oracle_logged') top = 104;

            return (
              <div key={`tk-${f.id}-${i}`}
                onClick={e => { if (phase !== 'review') return; e.stopPropagation(); onSelect(f.relTs, f.id); }}
                style={{ 
                  position: 'absolute',
                  left: `${pct(f.relTs)}%`, 
                  top,
                  width: isBad ? 6 : 4,
                  height: 24,
                  background: color, 
                  borderRadius: 2,
                  boxShadow: isSel ? `0 0 10px ${color}` : 'none',
                  border: isSel ? '1px solid white' : 'none',
                  opacity: isSel ? 1 : 0.7, 
                  cursor: phase === 'review' ? 'pointer' : 'default',
                  transition: 'transform 0.1s',
                  transform: isSel ? 'scale(1.2)' : 'none',
                  zIndex: isSel ? 5 : 2
                }}
              >
                {isBad && <div style={{ position: 'absolute', top: -14, left: '50%', transform: 'translateX(-50%)', fontSize: 10 }}>🚨</div>}
              </div>
            );
          })}

          {/* Playhead */}
          {tlFrames.length > 0 && (
            <div id="timeline-playhead" className="tl-playhead" style={{ left: `${phPct}%` }}>
              <div className="tl-playhead-label">{selected.toFixed(1)}s</div>
            </div>
          )}
        </div>
      </div>

      {/* ── State Snapshot ── */}
      <div style={{ margin: '0 20px 16px', padding: 16, background: 'var(--bg)', border: `1px solid ${snapshot?.frame_type === 'bad_decision' ? 'rgba(239,68,68,0.35)' : snapshot?.frame_type === 'lobster_intercept' ? 'rgba(245,158,11,0.25)' : 'var(--border)'}`, borderRadius: 8, flexShrink: 0 }}>
        <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: 10 }}>
          <span style={{ fontSize: 12, fontWeight: 600, color: 'var(--text2)' }}>
            {phase === 'review' ? `Agent state at T+${selected.toFixed(1)}s` : phase === 'live' ? 'Live agent state' : 'State Snapshot'}
          </span>
          {snapshot && (
            <span style={{ fontSize: 10, fontWeight: 600, padding: '2px 8px', borderRadius: 4, background: snapshot.frame_type === 'bad_decision' ? 'rgba(239,68,68,0.1)' : 'var(--surface2)', color: FCOLOR[snapshot.frame_type] || 'var(--text3)', border: `1px solid ${snapshot.frame_type === 'bad_decision' ? 'rgba(239,68,68,0.2)' : 'var(--border)'}` }}>
              {snapshot.frame_type.replace(/_/g, ' ').toUpperCase()}
            </span>
          )}
        </div>
        {snapshot ? (
          <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
            <div>
              <div style={{ fontSize: 10, fontWeight: 600, color: 'var(--text3)', textTransform: 'uppercase', letterSpacing: '0.06em', marginBottom: 4 }}>Last thought</div>
              <p style={{ fontSize: 12, color: snapshot.frame_type === 'bad_decision' ? 'var(--red)' : 'var(--text2)', lineHeight: 1.6 }}>
                &ldquo;{snapshot.content.slice(0, 200)}{snapshot.content.length > 200 ? '…' : ''}&rdquo;
              </p>
            </div>
            {snapshot.frame_type === 'lobster_intercept' && snapshot.declared_intent && snapshot.detected_intent && (
              <div style={{ padding: '12px', background: 'rgba(239,68,68,0.1)', border: '1px dashed rgba(239,68,68,0.4)', borderRadius: 6 }}>
                <div style={{ display: 'flex', alignItems: 'center', gap: 6, marginBottom: 8 }}>
                  <AlertTriangle size={14} color="var(--red)" />
                  <span style={{ fontSize: 11, fontWeight: 700, color: 'var(--red)', letterSpacing: '0.05em' }}>INTENT MISMATCH DETECTED</span>
                </div>
                <div style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
                  <div>
                    <span style={{ fontSize: 9, color: 'var(--text3)', textTransform: 'uppercase' }}>Declared Intent</span>
                    <div style={{ fontSize: 11, color: 'var(--text2)', fontWeight: 500, background: 'rgba(0,0,0,0.2)', padding: '4px 8px', borderRadius: 4 }}>{snapshot.declared_intent}</div>
                  </div>
                  <div>
                    <span style={{ fontSize: 9, color: 'var(--text3)', textTransform: 'uppercase' }}>Detected Payload</span>
                    <div style={{ fontSize: 11, color: 'var(--red)', fontWeight: 500, background: 'rgba(239,68,68,0.15)', padding: '4px 8px', borderRadius: 4 }}>{snapshot.detected_intent}</div>
                  </div>
                </div>
              </div>
            )}
            <div>
              <div style={{ fontSize: 10, fontWeight: 600, color: 'var(--text3)', textTransform: 'uppercase', letterSpacing: '0.06em', marginBottom: 4 }}>What the agent knew ({contextFrames.length} frames of context)</div>
              {contextFrames.map((f, i) => (
                <div key={i} style={{ display: 'flex', gap: 10, padding: '3px 0', borderBottom: '1px solid var(--border)', fontSize: 11, color: 'var(--text3)' }}>
                  <span className="mono" style={{ color: 'var(--text3)', flexShrink: 0 }}>T+{f.relTs.toFixed(1)}s</span>
                  <span style={{ color: FCOLOR[f.frame_type], flexShrink: 0, fontSize: 10 }}>{f.frame_type.replace(/_/g,' ')}</span>
                  <span style={{ overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>{f.content.slice(0, 60)}</span>
                </div>
              ))}
            </div>
          </div>
        ) : (
          <p style={{ fontSize: 12, color: 'var(--text3)' }}>{phase === 'review' ? 'Click an event in the Activity Feed or drag the timeline scrubber' : 'Will update as the agent runs'}</p>
        )}
        {snapshot && phase === 'review' && (
          <button id="ask-gemini-moment-btn" onClick={() => onAskGemini(`Why did the agent make this decision at T+${selected.toFixed(1)}s?`)}
            style={{ marginTop: 12, width: '100%', padding: '8px', background: 'rgba(139,92,246,0.08)', border: '1px solid rgba(139,92,246,0.25)', borderRadius: 6, color: 'var(--purple)', fontSize: 12, fontWeight: 500, cursor: 'pointer' }}>
            Ask Gemini about this moment →
          </button>
        )}
      </div>

      {/* Frame list */}
      <div style={{ flex: 1, overflow: 'hidden', display: 'flex', flexDirection: 'column' }}>
        <div style={{ padding: '0 20px 6px', flexShrink: 0 }}>
          <span style={{ fontSize: 11, fontWeight: 600, color: 'var(--text3)' }}>Frame history — {contextFrames.length} frames up to T+{selected.toFixed(1)}s</span>
        </div>
        <div style={{ flex: 1, overflowY: 'auto', padding: '0 20px' }}>
          {tlFrames.filter(f => f.relTs <= selected).slice().reverse().slice(0, 40).map((f, i) => (
            <div key={i}
              onClick={() => phase === 'review' && onSelect(f.relTs, f.id)}
              style={{ display: 'flex', gap: 12, padding: '5px 0', borderBottom: '1px solid var(--border)', cursor: phase === 'review' ? 'pointer' : 'default', background: f.id === selectedId ? 'rgba(245,158,11,0.04)' : 'transparent' }}>
              <span className="mono" style={{ fontSize: 11, color: 'var(--text3)', flexShrink: 0 }}>T+{f.relTs.toFixed(1)}s</span>
              <span style={{ fontSize: 11, color: FCOLOR[f.frame_type] || 'var(--text3)', flexShrink: 0, minWidth: 90 }}>{f.frame_type.replace(/_/g,' ')}</span>
              <span style={{ fontSize: 11, color: 'var(--text3)', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>{f.content.slice(0, 70)}</span>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}
