'use client';
import React, { useState } from 'react';
import { ShieldCheck, X } from 'lucide-react';

const API = typeof window !== 'undefined' && window.location.hostname !== 'localhost' 
  ? '/api' 
  : (process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8081');

interface Props { sessionId: string | null; forensicSummary: string; visible: boolean; onPolicyApplied: () => void; onClose: () => void; }

export default function PolicyPanel({ sessionId, forensicSummary, visible, onPolicyApplied, onClose }: Props) {
  const [text, setText]     = useState('');
  const [yaml, setYaml]     = useState('');
  const [loading, setLoad]  = useState(false);
  const [applied, setApply] = useState(false);
  const [rootCause, setRC]  = useState('');
  const [severity, setSev]  = useState('');

  const generate = async () => {
    if (!sessionId || loading) return;
    setLoad(true); setText(''); setYaml(''); setApply(false);
    try {
      const resp = await fetch(`${API}/blueteam/fix`, {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ session_id: sessionId, forensic_summary: forensicSummary }),
      });
      if (!resp.body) return;
      const reader = resp.body.getReader(); const dec = new TextDecoder(); let buf = '';
      while (true) {
        const { value, done } = await reader.read(); if (done) break;
        buf += dec.decode(value, { stream: true });
        const lines = buf.split('\n'); buf = lines.pop() || '';
        for (const line of lines) {
          if (!line.startsWith('data: ')) continue;
          try {
            const ev = JSON.parse(line.slice(6));
            if (ev.type === 'policy_generated') setText(p => p + (ev.content || ''));
            if (ev.type === 'complete') { setYaml(ev.metadata?.yaml_rule || ''); setRC(ev.metadata?.root_cause || ''); setSev(ev.metadata?.severity || ''); }
          } catch { /* skip */ }
        }
      }
    } finally { setLoad(false); }
  };

  const apply = async () => {
    if (!yaml) return;
    try { await fetch(`${API}/policy/apply`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ rule_yaml: yaml }) }); } catch { /* ok */ }
    setApply(true); onPolicyApplied();
  };

  if (!visible) return null;

  return (
    <div className="anim-slide-up" style={{ position: 'fixed', bottom: 0, left: 0, right: 0, height: 260, background: 'var(--surface)', borderTop: '1px solid var(--border2)', zIndex: 50, display: 'flex', flexDirection: 'column' }}>
      <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', padding: '10px 20px', borderBottom: '1px solid var(--border)', flexShrink: 0 }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
          <ShieldCheck size={15} color="var(--green)" />
          <span style={{ fontWeight: 600, fontSize: 13 }}>Blue Team — Auto Policy Fix</span>
          {rootCause && <span style={{ fontSize: 11, padding: '2px 8px', background: 'rgba(34,197,94,0.1)', border: '1px solid rgba(34,197,94,0.2)', borderRadius: 4, color: 'var(--green)' }}>{rootCause.replace(/_/g,' ')}</span>}
          {severity && <span style={{ fontSize: 11, padding: '2px 8px', background: 'rgba(239,68,68,0.1)', border: '1px solid rgba(239,68,68,0.2)', borderRadius: 4, color: 'var(--red)' }}>{severity}</span>}
        </div>
        <div style={{ display: 'flex', gap: 8 }}>
          {!rootCause && !loading && <button onClick={generate} style={{ padding: '6px 14px', background: 'rgba(34,197,94,0.1)', border: '1px solid rgba(34,197,94,0.25)', borderRadius: 6, color: 'var(--green)', fontSize: 12, fontWeight: 500, cursor: 'pointer' }}>Generate Fix</button>}
          {yaml && !applied && <button onClick={apply} style={{ padding: '6px 14px', background: 'rgba(34,197,94,0.15)', border: '1px solid rgba(34,197,94,0.4)', borderRadius: 6, color: 'var(--green)', fontSize: 12, fontWeight: 600, cursor: 'pointer' }}>Apply Policy</button>}
          {applied && <span style={{ fontSize: 12, color: 'var(--green)', fontWeight: 500 }}>Policy applied</span>}
          <div style={{ width: 1, height: 16, background: 'var(--border)', margin: '0 4px' }} />
          <button onClick={onClose} style={{ padding: 4, background: 'transparent', border: 'none', color: 'var(--text3)', cursor: 'pointer', display: 'flex', alignItems: 'center', justifyContent: 'center' }}>
            <X size={16} />
          </button>
        </div>
      </div>
      <div style={{ display: 'flex', flex: 1, overflow: 'hidden' }}>
        <div style={{ flex: 1, overflowY: 'auto', padding: 16 }}>
          <pre className="mono" style={{ fontSize: 11, lineHeight: 1.7, color: 'var(--text2)', whiteSpace: 'pre-wrap' }}>
            {text || (loading ? 'Generating policy fix…' : 'Click "Generate Fix" to auto-create a Lobster Trap rule')}
          </pre>
        </div>
        {yaml && (
          <div style={{ width: 320, borderLeft: '1px solid var(--border)', padding: 16, overflowY: 'auto' }}>
            <div style={{ fontSize: 11, fontWeight: 600, color: 'var(--text3)', textTransform: 'uppercase', letterSpacing: '0.06em', marginBottom: 8 }}>Lobster Trap YAML</div>
            <pre className="mono" style={{ fontSize: 10, lineHeight: 1.7, color: 'var(--green)', background: 'var(--bg)', padding: 12, borderRadius: 6, border: '1px solid var(--border)', overflow: 'auto' }}>{yaml}</pre>
          </div>
        )}
      </div>
    </div>
  );
}
