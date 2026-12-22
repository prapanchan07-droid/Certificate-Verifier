function ScanBar({ label, value, color }) {
  if (value === null || value === undefined) {
    return (
      <div className="flex justify-between items-baseline text-xs">
        <span className="text-ink-soft">{label}</span>
        <span className="text-ink-muted">Not analysed</span>
      </div>
    );
  }
  const numeric = Number.isFinite(Number(value)) ? Number(value) : 0;
  const pct = Math.min(100, Math.max(0, Math.round(numeric * 100)));
  return (
    <div>
      <div className="flex justify-between items-baseline text-xs mb-1.5">
        <span className="text-ink-soft">{label}</span>
        <span className="font-mono font-medium text-ink">{pct}%</span>
      </div>
      <div className="h-1.5 bg-slate-100 rounded-full overflow-hidden">
        <div
          className="h-full rounded-full transition-all duration-700 ease-out"
          style={{ width: `${pct}%`, backgroundColor: color }}
        />
      </div>
    </div>
  );
}

export default function VerificationMetrics({ results }) {
  const { ai_match_score, tamper_probability, ml_verification, decision_details } = results;

  const cnnProb = ml_verification?.cnn_tamper_prob ?? decision_details?.cnn_probability;
  const rfProb = ml_verification?.rf_probability ?? decision_details?.rf_confidence;

  return (
    <div className="bg-white border border-line rounded-lg p-5 space-y-4">
      <h3 className="font-display text-sm font-semibold text-ink">
        Scan &amp; AI metrics
      </h3>
      <ScanBar label="Layout match" value={ai_match_score} color="#1A5CFF" />
      <ScanBar label="Tamper likelihood" value={tamper_probability} color="#DC2626" />
      {cnnProb !== undefined && cnnProb !== null && (
        <ScanBar label="CNN forgery score" value={cnnProb} color="#D97706" />
      )}
      {rfProb !== undefined && rfProb !== null && (
        <ScanBar label="Model confidence" value={rfProb} color="#059669" />
      )}
    </div>
  );
}
