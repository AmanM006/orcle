'use client';

import React from 'react';

const API = typeof window !== 'undefined' && window.location.hostname !== 'localhost' 
  ? '/api' 
  : (process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8081');

interface ReportModalProps {
  sessionId: string;
  onClose: () => void;
}

export default function ReportModal({ sessionId, onClose }: ReportModalProps) {
  const [loading, setLoading] = React.useState(true);
  const reportUrl = `${API}/report/${sessionId}`;

  const handleDownload = () => {
    const a = document.createElement('a');
    a.href = reportUrl;
    a.download = `oracle-report-${sessionId.slice(0, 8)}.pdf`;
    a.click();
  };

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center animate-fade-in"
      style={{ background: 'rgba(7,8,9,0.92)', backdropFilter: 'blur(8px)' }}
      onClick={(e) => { if (e.target === e.currentTarget) onClose(); }}
    >
      <div
        className="oracle-panel rounded-lg overflow-hidden flex flex-col"
        style={{ width: '820px', height: '80vh', border: '1px solid rgba(245,166,35,0.4)', boxShadow: '0 0 48px rgba(245,166,35,0.1)' }}
      >
        {/* Header */}
        <div className="flex items-center justify-between px-4 py-3 border-b border-oracle-border" style={{ flexShrink: 0 }}>
          <div className="flex items-center gap-3">
            <span className="text-oracle-amber font-bold tracking-wider">◈ ORACLE</span>
            <span className="section-label">FORENSIC INCIDENT REPORT</span>
            <span className="badge badge-amber">PDF</span>
          </div>
          <div className="flex items-center gap-2">
            <span className="text-oracle-gray text-xs">Session: {sessionId.slice(0, 12).toUpperCase()}</span>
            <button
              id="download-report-btn"
              onClick={handleDownload}
              className="btn-oracle btn-amber"
            >
              ↓ DOWNLOAD PDF
            </button>
            <button
              id="close-report-modal-btn"
              onClick={onClose}
              className="btn-oracle btn-amber"
              style={{ padding: '4px 10px' }}
            >
              ✕
            </button>
          </div>
        </div>

        {/* PDF iframe */}
        <div className="flex-1 bg-black relative">
          {loading && (
            <div className="absolute inset-0 flex flex-col items-center justify-center gap-4 text-oracle-gray">
              <div className="animate-spin rounded-full h-8 w-8 border-2 border-oracle-amber border-t-transparent" />
              <span className="text-sm">Generating Forensic Report...</span>
            </div>
          )}
          <iframe
            src={reportUrl}
            onLoad={() => setLoading(false)}
            title="ORACLE Forensic Report"
            className="w-full h-full border-0"
            style={{ background: '#000', opacity: loading ? 0 : 1, transition: 'opacity 0.3s' }}
          />
        </div>

        {/* Footer */}
        <div
          className="flex items-center justify-between px-4 py-2 border-t border-oracle-border"
          style={{ flexShrink: 0 }}
        >
          <div className="flex items-center gap-4">
            <span className="text-oracle-gray" style={{ fontSize: '10px' }}>
              ◈ ORACLE — AI Agent Flight Recorder
            </span>
            <span className="text-oracle-gray" style={{ fontSize: '10px' }}>
              SHA256 ledger-sealed
            </span>
            <span className="text-oracle-gray" style={{ fontSize: '10px' }}>
              Gemini 1.5 Pro forensic analysis
            </span>
          </div>
          <div className="flex items-center gap-2">
            <span className="badge badge-amber">SOC2 CC7.2</span>
            <span className="badge badge-amber">GDPR Art.22</span>
            <span className="badge badge-amber">MiFID II</span>
          </div>
        </div>
      </div>
    </div>
  );
}
