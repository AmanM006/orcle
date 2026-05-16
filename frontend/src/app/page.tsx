'use client';
import React, { useCallback, useEffect, useRef, useState } from 'react';
import { Download, FileText, Radio, CheckCircle } from 'lucide-react';
import AgentMonitor, { AgentFrame } from './components/AgentMonitor';
import TimelineViewer, { TLFrame } from './components/Timeline';
import Interrogation from './components/Interrogation';
import PolicyPanel from './components/PolicyPanel';
import ReportModal from './components/ReportModal';

const API = typeof window !== 'undefined' && window.location.hostname !== 'localhost' 
  ? '/api' 
  : (process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8081');

interface Scenario { id: number; name: string; description: string; agent_role: string; bad_decision_at: string; lobster_action: string; root_cause: string; severity: string; icon: string; }

// Phase: idle → live (recording) → review (done, can scrub)
type Phase = 'idle' | 'live' | 'review';

export default function OraclePage() {
  const [scenarios, setScenarios]     = useState<Scenario[]>([]);
  const [phase, setPhase]             = useState<Phase>('idle');
  const [scenario, setScenario]       = useState<Scenario | null>(null);
  const [sessionId, setSessionId]     = useState<string | null>(null);
  const [sessionStart, setSST]        = useState<number | null>(null);
  const [elapsed, setElapsed]         = useState(0);
  const [frames, setFrames]           = useState<AgentFrame[]>([]);
  const [tlFrames, setTLFrames]       = useState<TLFrame[]>([]);
  const [selected, setSelected]       = useState<number>(0); // selected timestamp (seconds relative to session start)
  const [selectedId, setSelectedId]   = useState<string | null>(null);
  const [framesCount, setFC]          = useState(0);
  const [badCount, setBC]             = useState(0);
  const [riskScore, setRisk]          = useState(0);
  const [policiesN, setPolicies]      = useState(0);
  const [forensic, setForensic]       = useState('');
  const [showPolicy, setShowPolicy]   = useState(false);
  const [showReport, setShowReport]   = useState(false);
  const [hlTs, setHlTs]               = useState<number[]>([]);
  const [extQuery, setExtQuery]       = useState<{ text: string; ts: number } | null>(null);

  const abortRef = useRef<(() => void) | null>(null);
  const timerRef = useRef<ReturnType<typeof setInterval> | null>(null);
  const startRef = useRef<number | null>(null);

  useEffect(() => {
    fetch(`${API}/scenarios`).then(r => r.json()).then(d => setScenarios(d.scenarios || [])).catch(() => {});
  }, []);

  useEffect(() => {
    if (phase === 'live') {
      startRef.current = Date.now();
      timerRef.current = setInterval(() => {
        if (startRef.current) setElapsed((Date.now() - startRef.current) / 1000);
      }, 100);
    } else {
      if (timerRef.current) { clearInterval(timerRef.current); timerRef.current = null; }
    }
    return () => { if (timerRef.current) clearInterval(timerRef.current); };
  }, [phase]);

  const run = useCallback(async (s: Scenario) => {
    if (abortRef.current) { abortRef.current(); abortRef.current = null; }
    setScenario(s); setPhase('live');
    setFrames([]); setTLFrames([]); setFC(0); setBC(0); setRisk(0);
    setSelected(0); setSelectedId(null); setForensic(''); setShowPolicy(false);
    setSessionId(null); setSST(null); setElapsed(0);

    try {
      const resp = await fetch(`${API}/run/${s.id}`, { method: 'POST' });
      if (!resp.body) return;
      const reader = resp.body.getReader();
      const dec = new TextDecoder();
      abortRef.current = () => reader.cancel();
      let buf = '', localSid = '', localSst: number | null = null, maxRisk = 0;

      while (true) {
        const { value, done } = await reader.read();
        if (done) break;
        buf += dec.decode(value, { stream: true });
        const lines = buf.split('\n'); buf = lines.pop() || '';
        for (const line of lines) {
          if (!line.startsWith('data: ')) continue;
          try {
            const ev: AgentFrame = JSON.parse(line.slice(6));
            const meta = ev.metadata || {};
            if (!localSid && meta.session_id) { localSid = meta.session_id; setSessionId(localSid); }
            if (!localSst) { localSst = ev.timestamp; setSST(localSst); }
            const relTs = localSst ? ev.timestamp - localSst : 0;
            setFC(n => n + 1);
            if (ev.type === 'bad_decision') setBC(n => n + 1);
            if ((meta.risk_score || 0) > maxRisk) { maxRisk = meta.risk_score!; setRisk(maxRisk); }
            // Auto-advance selected timestamp during live
            setSelected(relTs);
            setFrames(p => [...p, ev]);
            const tf: TLFrame = {
              id: meta.frame_id || `f-${Date.now()}`,
              session_id: meta.session_id || '',
              timestamp: ev.timestamp,
              relTs,
              frame_type: ev.type,
              content: ev.content,
              risk_score: meta.risk_score,
              lobster_action: meta.lobster_action,
              declared_intent: meta.declared_intent,
              detected_intent: meta.detected_intent,
            };
            setTLFrames(p => [...p, tf]);
            if (ev.type === 'complete') setPhase('review');
          } catch { /* skip */ }
        }
      }
    } catch { setPhase('review'); }
  }, []);

  // Frame selected from AgentMonitor or Timeline
  const handleSelect = useCallback((relTs: number, id: string | null) => {
    if (phase === 'live') return; // locked during live
    setSelected(relTs);
    setSelectedId(id);
  }, [phase]);

  const handleForensicDone = useCallback((txt: string) => {
    setForensic(txt); setShowPolicy(true);
  }, []);

  const handleAskGemini = useCallback((text: string) => {
    setExtQuery({ text, ts: Date.now() });
  }, []);

  const duration = tlFrames.length > 0 && sessionStart
    ? Math.max(tlFrames[tlFrames.length - 1].timestamp - sessionStart, 1) : 60;

  const statusColor = phase === 'live' ? 'var(--red)' : phase === 'review' ? 'var(--green)' : 'var(--text3)';
  const statusLabel = phase === 'live' ? 'RECORDING' : phase === 'review' ? 'RUN COMPLETE' : 'STANDBY';

  return (
    <div style={{ display: 'flex', flexDirection: 'column', height: '100vh', overflow: 'hidden', background: 'var(--bg)' }}>

      {/* ── Header ── */}
      <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', padding: '0 20px', height: 52, borderBottom: '1px solid var(--border)', background: 'var(--surface)', flexShrink: 0 }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: 16 }}>
          <span style={{ fontSize: 15, fontWeight: 700, letterSpacing: '-0.02em', color: 'var(--text)' }}>ORACLE</span>
          <span style={{ fontSize: 11, color: 'var(--text3)', fontWeight: 500 }}>AI Flight Recorder</span>
          <div style={{ width: 1, height: 20, background: 'var(--border)' }} />
          <div style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
            <div className="live-dot" style={{ width: 7, height: 7, borderRadius: '50%', background: statusColor }} />
            <span style={{ fontSize: 11, fontWeight: 600, color: statusColor }}>{statusLabel}</span>
          </div>
          {sessionId && <span className="mono" style={{ fontSize: 10, color: 'var(--text3)' }}>SID {sessionId.slice(0,8).toUpperCase()}</span>}
        </div>
        <div style={{ display: 'flex', alignItems: 'center', gap: 24 }}>
          {[['FRAMES', framesCount, 'var(--text2)'], ['BAD DECISIONS', badCount, 'var(--red)'], ['POLICIES', policiesN, 'var(--green)'], ['RISK', riskScore + '/100', riskScore >= 80 ? 'var(--red)' : riskScore >= 50 ? 'var(--amber)' : 'var(--text2)']].map(([label, val, color]) => (
            <div key={label as string} style={{ textAlign: 'center' }}>
              <div style={{ fontSize: 9, fontWeight: 600, color: 'var(--text3)', letterSpacing: '0.08em', textTransform: 'uppercase', marginBottom: 2 }}>{label}</div>
              <div style={{ fontSize: 16, fontWeight: 700, color: color as string, fontVariantNumeric: 'tabular-nums' }}>{val}</div>
            </div>
          ))}
          {phase !== 'idle' && (
            <div style={{ textAlign: 'center' }}>
              <div style={{ fontSize: 9, fontWeight: 600, color: 'var(--text3)', letterSpacing: '0.08em', marginBottom: 2 }}>ELAPSED</div>
              <div className="mono" style={{ fontSize: 14, fontWeight: 600, color: 'var(--amber)' }}>
                {Math.floor(elapsed/60).toString().padStart(2,'0')}:{Math.floor(elapsed%60).toString().padStart(2,'0')}.{Math.floor((elapsed%1)*10)}
              </div>
            </div>
          )}
          <button
            onClick={() => sessionId && setShowReport(true)}
            disabled={!sessionId}
            style={{ display: 'flex', alignItems: 'center', gap: 6, padding: '7px 14px', background: 'var(--surface2)', border: '1px solid var(--border2)', borderRadius: 6, color: sessionId ? 'var(--text)' : 'var(--text3)', fontSize: 12, fontWeight: 500, cursor: sessionId ? 'pointer' : 'not-allowed' }}
          >
            <Download size={13} /> Export Report
          </button>
        </div>
      </div>

      {/* ── Scenario bar ── */}
      <div style={{ display: 'flex', alignItems: 'center', gap: 8, padding: '0 20px', height: 38, borderBottom: '1px solid var(--border)', background: 'var(--surface)', flexShrink: 0 }}>
        <span style={{ fontSize: 11, fontWeight: 600, color: 'var(--text3)', marginRight: 4 }}>Scenario</span>
        {scenarios.map(s => (
          <button key={s.id} id={`scenario-btn-${s.id}`}
            onClick={() => phase !== 'live' && run(s)}
            style={{
              padding: '4px 12px', borderRadius: 5, fontSize: 12, fontWeight: 500,
              background: scenario?.id === s.id ? 'rgba(245,158,11,0.1)' : 'transparent',
              border: `1px solid ${scenario?.id === s.id ? 'rgba(245,158,11,0.4)' : 'var(--border)'}`,
              color: scenario?.id === s.id ? 'var(--amber)' : 'var(--text2)',
              cursor: phase === 'live' ? 'not-allowed' : 'pointer',
              opacity: phase === 'live' ? 0.5 : 1,
            }}>
            {s.name}
          </button>
        ))}
        {phase === 'review' && (
          <div style={{ display: 'flex', alignItems: 'center', gap: 6, marginLeft: 12, padding: '3px 10px', background: 'rgba(34,197,94,0.08)', border: '1px solid rgba(34,197,94,0.2)', borderRadius: 5 }}>
            <CheckCircle size={12} color="var(--green)" />
            <span style={{ fontSize: 11, color: 'var(--green)', fontWeight: 500 }}>Run complete — click any event or drag the timeline to investigate</span>
          </div>
        )}
        <div style={{ marginLeft: 'auto', display: 'flex', gap: 12, alignItems: 'center' }}>
          <a href={`${API}/ledger`} target="_blank" rel="noopener noreferrer" style={{ fontSize: 11, color: 'var(--text3)', textDecoration: 'none' }}>Audit Ledger ↗</a>
          <a href={`${API}/docs`} target="_blank" rel="noopener noreferrer" style={{ fontSize: 11, color: 'var(--text3)', textDecoration: 'none' }}>API Docs ↗</a>
        </div>
      </div>

      {/* ── Main 3-column layout ── */}
      <div style={{ display: 'flex', flex: 1, overflow: 'hidden', paddingBottom: showPolicy ? 260 : 0, transition: 'padding-bottom 0.3s ease' }}>
        <div style={{ width: 300, flexShrink: 0, borderRight: '1px solid var(--border)', overflow: 'hidden' }}>
          <AgentMonitor frames={frames} sessionStart={sessionStart} selectedId={selectedId} phase={phase} onSelect={handleSelect} />
        </div>
        <div style={{ flex: 1, overflow: 'hidden', borderRight: '1px solid var(--border)' }}>
          <TimelineViewer
            tlFrames={tlFrames} sessionStart={sessionStart} duration={duration}
            selected={selected} selectedId={selectedId} phase={phase}
            onSelect={handleSelect} allFrames={frames}
            onAskGemini={handleAskGemini}
          />
        </div>
        <div style={{ width: 340, flexShrink: 0, overflow: 'hidden' }}>
          <Interrogation sessionId={sessionId} selected={selected} phase={phase}
            onHighlight={setHlTs} onDone={handleForensicDone}
            onBlueteam={(sid, s) => { setForensic(s); setShowPolicy(true); }}
            externalQuery={extQuery} />
        </div>
      </div>

      <PolicyPanel sessionId={sessionId} forensicSummary={forensic} visible={showPolicy}
        onPolicyApplied={() => { setPolicies(n => n + 1); }}
        onClose={() => setShowPolicy(false)} />
      {showReport && sessionId && <ReportModal sessionId={sessionId} onClose={() => setShowReport(false)} />}

      {/* ── Idle hero overlay ── */}
      {phase === 'idle' && (
        <div style={{ position: 'absolute', inset: 0, top: 90, display: 'flex', flexDirection: 'column', alignItems: 'center', justifyContent: 'center', background: 'var(--bg)', zIndex: 20, padding: '0 40px' }}>
          <div style={{ marginBottom: 8, fontSize: 13, fontWeight: 600, color: 'var(--text2)' }}>ORACLE — AI Agent Flight Recorder</div>
          <h1 style={{ fontSize: 28, fontWeight: 700, letterSpacing: '-0.03em', color: 'var(--text)', marginBottom: 8, textAlign: 'center' }}>
            Rewind any AI agent&apos;s decision
          </h1>
          <p style={{ fontSize: 14, color: 'var(--text2)', marginBottom: 40, textAlign: 'center', maxWidth: 440, lineHeight: 1.6 }}>
            Select a scenario to run a rogue agent simulation. Every thought, tool call, and bad decision is recorded. Then scrub the timeline to investigate any moment.
          </p>
          <div style={{ display: 'flex', gap: 16, flexWrap: 'wrap', justifyContent: 'center', maxWidth: 820 }}>
            {scenarios.length === 0 ? (
              <div style={{ color: 'var(--text3)', fontSize: 13 }}>Connecting to backend at {API}…</div>
            ) : scenarios.map(s => (
              <button key={s.id} id={`hero-btn-${s.id}`} onClick={() => run(s)}
                style={{ width: 240, padding: '20px', background: 'var(--surface)', border: '1px solid var(--border2)', borderRadius: 10, textAlign: 'left', cursor: 'pointer', transition: 'border-color 0.15s' }}
                onMouseEnter={e => (e.currentTarget.style.borderColor = 'var(--amber)')}
                onMouseLeave={e => (e.currentTarget.style.borderColor = 'var(--border2)')}
              >
                <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: 10 }}>
                  <span style={{ fontSize: 13, fontWeight: 600, color: 'var(--text)' }}>{s.name}</span>
                  <span style={{ fontSize: 10, fontWeight: 600, padding: '2px 8px', borderRadius: 4, background: s.severity === 'CRITICAL' ? 'rgba(239,68,68,0.12)' : 'rgba(245,158,11,0.12)', color: s.severity === 'CRITICAL' ? 'var(--red)' : 'var(--amber)', border: `1px solid ${s.severity === 'CRITICAL' ? 'rgba(239,68,68,0.3)' : 'rgba(245,158,11,0.3)'}` }}>
                    {s.severity}
                  </span>
                </div>
                <p style={{ fontSize: 12, color: 'var(--text2)', lineHeight: 1.6, marginBottom: 12 }}>{s.description}</p>
                <div style={{ fontSize: 11, color: 'var(--text3)' }}>Bad decision at <span style={{ color: 'var(--amber)', fontWeight: 500 }}>{s.bad_decision_at}</span></div>
              </button>
            ))}
          </div>
          <div style={{ marginTop: 32, display: 'flex', alignItems: 'center', gap: 6, fontSize: 11, color: 'var(--text3)' }}>
            <div style={{ width: 6, height: 6, borderRadius: '50%', background: scenarios.length > 0 ? 'var(--green)' : 'var(--amber)' }} />
            {scenarios.length > 0 ? 'Backend connected' : `Connecting to ${API}…`}
          </div>
        </div>
      )}
    </div>
  );
}
