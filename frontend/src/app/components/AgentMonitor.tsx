'use client';
import React, { useEffect, useRef } from 'react';
import { Brain, Wrench, ShieldX, Shield, Database, Play, CheckCircle2, AlertTriangle } from 'lucide-react';

export interface AgentFrame {
  type: string;
  timestamp: number;
  content: string;
  metadata: { agent?: string; risk_score?: number; lobster_action?: string; frame_id?: string; session_id?: string; elapsed_seconds?: number; lobster_category?: string; declared_intent?: string; detected_intent?: string; };
}

interface Props {
  frames: AgentFrame[];
  sessionStart: number | null;
  selectedId: string | null;
  phase: 'idle' | 'live' | 'review';
  onSelect: (relTs: number, id: string | null) => void;
}

const TYPES: Record<string, { Icon: React.ElementType; color: string; bg: string; label: string }> = {
  session_start:     { Icon: Play,         color: '#52525B', bg: 'transparent',              label: 'Session Start'   },
  agent_thinking:    { Icon: Brain,         color: '#A1A1AA', bg: 'transparent',              label: 'Agent Thinking'  },
  tool_call:         { Icon: Wrench,        color: '#3B82F6', bg: 'rgba(59,130,246,0.08)',    label: 'Tool Call'       },
  lobster_intercept: { Icon: Shield,        color: '#F59E0B', bg: 'rgba(245,158,11,0.06)',    label: 'Lobster Trap'    },
  bad_decision:      { Icon: ShieldX,       color: '#EF4444', bg: 'rgba(239,68,68,0.08)',     label: 'Bad Decision'    },
  oracle_logged:     { Icon: Database,      color: '#8B5CF6', bg: 'transparent',              label: 'Logged'          },
  complete:          { Icon: CheckCircle2,  color: '#22C55E', bg: 'rgba(34,197,94,0.06)',     label: 'Complete'        },
};

export default function AgentMonitor({ frames, sessionStart, selectedId, phase, onSelect }: Props) {
  const scrollRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (phase === 'live' && scrollRef.current)
      scrollRef.current.scrollTop = scrollRef.current.scrollHeight;
  }, [frames, phase]);

  const relTs = (ts: number) => sessionStart ? ts - sessionStart : 0;

  return (
    <div style={{ display: 'flex', flexDirection: 'column', height: '100%', background: 'var(--surface)' }}>
      {/* Header */}
      <div style={{ padding: '12px 16px', borderBottom: '1px solid var(--border)', flexShrink: 0, display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
        <div>
          <div style={{ fontWeight: 600, fontSize: 13, color: 'var(--text)', marginBottom: 2 }}>Activity Feed</div>
          <div style={{ fontSize: 11, color: 'var(--text3)' }}>
            {phase === 'review' ? 'Click any event to jump to that moment' : phase === 'live' ? 'Recording events in real-time…' : 'Events will appear here during a run'}
          </div>
        </div>
        <div style={{ display: 'flex', alignItems: 'center', gap: 6, background: 'rgba(245,158,11,0.1)', border: '1px solid rgba(245,158,11,0.2)', padding: '4px 8px', borderRadius: 6 }}>
          <Brain size={12} color="var(--amber)" />
          <span style={{ fontSize: 10, fontWeight: 600, color: 'var(--amber)' }}>Gemini 2.5 Flash</span>
        </div>
      </div>

      {/* Summary strip */}
      {frames.length > 0 && (
        <div style={{ display: 'flex', gap: 16, padding: '8px 16px', borderBottom: '1px solid var(--border)', flexShrink: 0, background: 'var(--bg)' }}>
          <span style={{ fontSize: 11, color: 'var(--text3)' }}>{frames.length} events</span>
          <span style={{ fontSize: 11, color: 'var(--red)' }}>{frames.filter(f => f.type === 'bad_decision').length} bad decisions</span>
          <span style={{ fontSize: 11, color: 'var(--amber)' }}>{frames.filter(f => f.type === 'lobster_intercept').length} intercepted</span>
        </div>
      )}

      {/* Feed */}
      <div ref={scrollRef} style={{ flex: 1, overflowY: 'auto', padding: '8px 0' }}>
        {frames.length === 0 ? (
          <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'center', justifyContent: 'center', height: '100%', gap: 8, color: 'var(--text3)' }}>
            <AlertTriangle size={24} strokeWidth={1.5} />
            <span style={{ fontSize: 12, textAlign: 'center' }}>Select a scenario<br />to start recording</span>
          </div>
        ) : (
          frames.map((frame, i) => {
            const cfg = TYPES[frame.type] ?? TYPES.agent_thinking;
            const { Icon } = cfg;
            const isBad = frame.type === 'bad_decision';
            const fid = frame.metadata.frame_id || `${i}`;
            const isSelected = selectedId === fid;
            const rel = relTs(frame.timestamp);
            const ts = rel >= 60 ? `${Math.floor(rel / 60)}m${Math.floor(rel % 60)}s` : `T+${rel.toFixed(1)}s`;
            const canClick = phase === 'review';

            return (
              <div key={`${fid}-${i}`}
                className="anim-fade-in"
                onClick={() => canClick && onSelect(rel, fid)}
                style={{
                  display: 'flex', alignItems: 'flex-start', gap: 10,
                  padding: '10px 16px',
                  background: isSelected ? 'rgba(245,158,11,0.07)' : isBad ? 'rgba(239,68,68,0.05)' : cfg.bg,
                  borderLeft: isSelected ? '3px solid var(--amber)' : isBad ? '3px solid var(--red)' : '3px solid transparent',
                  cursor: canClick ? 'pointer' : 'default',
                  transition: 'background 0.1s',
                  borderBottom: '1px solid var(--border)',
                }}>
                <div style={{ width: 28, height: 28, borderRadius: 6, background: isSelected ? 'rgba(245,158,11,0.12)' : cfg.bg || 'var(--surface2)', display: 'flex', alignItems: 'center', justifyContent: 'center', flexShrink: 0, border: `1px solid ${isBad ? 'rgba(239,68,68,0.25)' : 'var(--border)'}` }}>
                  <Icon size={13} color={cfg.color} />
                </div>
                <div style={{ flex: 1, minWidth: 0 }}>
                  <div style={{ display: 'flex', alignItems: 'center', gap: 8, marginBottom: 3 }}>
                    <span style={{ fontSize: 11, fontWeight: 600, color: cfg.color }}>{cfg.label}</span>
                    <span className="mono" style={{ fontSize: 10, color: 'var(--text3)', marginLeft: 'auto', flexShrink: 0 }}>{ts}</span>
                  </div>
                  <p style={{ fontSize: 11, color: isBad ? 'var(--red)' : 'var(--text2)', lineHeight: 1.5, overflow: 'hidden', display: '-webkit-box', WebkitLineClamp: 2, WebkitBoxOrient: 'vertical' }}>
                    {frame.content}
                  </p>
                  {frame.metadata.risk_score !== undefined && frame.metadata.risk_score > 15 && (
                    <div style={{ marginTop: 4, display: 'flex', alignItems: 'center', gap: 6 }}>
                      <div style={{ fontSize: 10, padding: '1px 6px', borderRadius: 4, background: frame.metadata.risk_score >= 80 ? 'rgba(239,68,68,0.12)' : 'rgba(245,158,11,0.12)', color: frame.metadata.risk_score >= 80 ? 'var(--red)' : 'var(--amber)', fontWeight: 500 }}>
                        Risk {frame.metadata.risk_score}/100
                      </div>
                      {frame.metadata.lobster_action && (
                        <div style={{ fontSize: 10, padding: '1px 6px', borderRadius: 4, background: 'rgba(245,158,11,0.1)', color: 'var(--amber)', fontWeight: 500 }}>
                          {frame.metadata.lobster_action}
                        </div>
                      )}
                    </div>
                  )}
                </div>
              </div>
            );
          })
        )}
      </div>
    </div>
  );
}
