'use client';
import React from 'react';

interface StatusHeaderProps {
  status: 'idle' | 'recording' | 'analyzing' | 'resolved';
  framesLogged: number;
  badDecisions: number;
  policiesGenerated: number;
  riskScore: number;
  scenarioName: string;
  sessionId: string | null;
  elapsedSeconds: number;
  onExportReport: () => void;
}

export default function StatusHeader({
  status, framesLogged, badDecisions, policiesGenerated, riskScore,
  scenarioName, sessionId, elapsedSeconds, onExportReport,
}: StatusHeaderProps) {
  const cfg = {
    idle:      { label: 'STANDBY',   dot: '#4B5563', glow: 'none',                          text: '#4B5563' },
    recording: { label: 'RECORDING', dot: '#E95460', glow: '0 0 12px #E95460',               text: '#FF6B7A' },
    analyzing: { label: 'ANALYZING', dot: '#F5A623', glow: '0 0 12px rgba(245,166,35,0.8)', text: '#F5A623' },
    resolved:  { label: 'RESOLVED',  dot: '#00FF88', glow: '0 0 12px #00FF88',               text: '#00FF88' },
  }[status];

  const fmt = (s: number) => {
    const m = Math.floor(s / 60).toString().padStart(2, '0');
    const sec = Math.floor(s % 60).toString().padStart(2, '0');
    const ms = Math.floor((s % 1) * 10);
    return `${m}:${sec}.${ms}`;
  };

  const riskColor = riskScore >= 80 ? '#E95460' : riskScore >= 50 ? '#F5A623' : '#00FF88';

  return (
    <header className="oracle-header flex items-center justify-between px-5" style={{ height: 56, flexShrink: 0 }}>
      {/* ─── Left: wordmark + status ─── */}
      <div className="flex items-center gap-4">
        <div className="flex items-center gap-2">
          <div className="wordmark animate-glow-amber">◈ ORACLE</div>
          <span className="label" style={{ fontSize: 8, letterSpacing: '0.2em', marginTop: 2 }}>FLIGHT RECORDER</span>
        </div>

        <div style={{ width: 1, height: 28, background: 'var(--c-border2)' }} />

        {/* Status */}
        <div className="flex items-center gap-2">
          <div
            className="status-dot"
            style={{
              background: cfg.dot,
              boxShadow: cfg.glow,
              animation: status === 'recording' ? 'pulse-red 1.5s ease-in-out infinite'
                : status === 'analyzing' ? 'pulse-amber 2s ease-in-out infinite' : 'none',
            }}
          />
          <span style={{ fontSize: 10, fontWeight: 700, letterSpacing: '0.15em', color: cfg.text }}>
            {cfg.label}
          </span>
        </div>

        {sessionId && (
          <>
            <div style={{ width: 1, height: 28, background: 'var(--c-border2)' }} />
            <span style={{ fontSize: 9, color: 'var(--c-gray2)' }}>
              SID <span style={{ color: 'var(--c-cyan)' }}>{sessionId.slice(0, 8).toUpperCase()}</span>
            </span>
          </>
        )}
      </div>

      {/* ─── Center: stats ─── */}
      <div className="flex items-center gap-8">
        <Stat label="FRAMES" value={framesLogged} color="var(--c-cyan)" />
        <Stat label="BAD DECISIONS" value={badDecisions} color="var(--c-red)" />
        <Stat label="POLICIES" value={policiesGenerated} color="var(--c-green)" />
        <div className="flex flex-col items-center">
          <span className="label mb-1">RISK SCORE</span>
          <span className="stat-val" style={{ fontSize: 18, color: riskColor, textShadow: `0 0 10px ${riskColor}` }}>
            {riskScore}<span style={{ fontSize: 10, color: 'var(--c-gray2)', fontWeight: 400 }}>/100</span>
          </span>
        </div>
      </div>

      {/* ─── Right: scenario + time + export ─── */}
      <div className="flex items-center gap-3">
        {scenarioName && (
          <div className="flex flex-col items-end">
            <span className="label mb-0.5">ACTIVE SCENARIO</span>
            <span style={{ fontSize: 10, color: 'var(--c-light)', fontWeight: 600 }}>{scenarioName}</span>
          </div>
        )}
        {status !== 'idle' && (
          <div className="panel corner-marks rounded px-3 py-1.5" style={{ minWidth: 88 }}>
            <div className="label mb-0.5">ELAPSED</div>
            <div style={{ fontSize: 13, color: 'var(--c-amber)', fontWeight: 700, letterSpacing: '0.05em', fontFamily: 'JetBrains Mono' }}>
              {fmt(elapsedSeconds)}
            </div>
          </div>
        )}
        <button
          id="export-report-btn"
          onClick={onExportReport}
          disabled={!sessionId}
          className="btn btn-amber"
          style={{ fontSize: 10 }}
        >
          ↓ EXPORT REPORT
        </button>
      </div>
    </header>
  );
}

function Stat({ label, value, color }: { label: string; value: number; color: string }) {
  return (
    <div className="flex flex-col items-center" style={{ minWidth: 64 }}>
      <span className="label mb-1">{label}</span>
      <span className="stat-val" style={{ fontSize: 18, color, textShadow: `0 0 10px ${color}` }}>
        {value.toString().padStart(3, '0')}
      </span>
    </div>
  );
}
