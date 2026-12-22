const VERDICT_STYLES = {
  GENUINE: "bg-teal-50 border-teal-200 text-registrar",
  SUSPICIOUS: "bg-amber-50 border-amber-200 text-caution",
  FAKE: "bg-red-50 border-red-200 text-seal",
  UNVERIFIED: "bg-slate-100 border-line text-ink-soft",
};

export function formatWhen(iso) {
  const date = new Date(iso);
  return Number.isNaN(date.getTime())
    ? "—"
    : date.toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" });
}

export function VerdictPill({ verdict }) {
  return (
    <span
      className={`select-none text-[11px] font-semibold px-2.5 py-0.5 rounded-full border ${
        VERDICT_STYLES[verdict] || VERDICT_STYLES.UNVERIFIED
      }`}
    >
      {verdict}
    </span>
  );
}

/** Rows come from GET /api/history or /api/admin/history. */
export default function HistoryTable({ rows, showUser = false }) {
  if (!rows.length) {
    return <p className="text-sm text-ink-soft py-8 text-center">No verifications found.</p>;
  }
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-sm text-left">
        <thead>
          <tr className="text-xs uppercase tracking-wide text-ink-muted border-b border-line">
            <th className="py-2 pr-4 font-semibold">When</th>
            {showUser && <th className="py-2 pr-4 font-semibold">User</th>}
            <th className="py-2 pr-4 font-semibold">Type</th>
            <th className="py-2 pr-4 font-semibold">File</th>
            <th className="py-2 pr-4 font-semibold">Verdict</th>
            <th className="py-2 pr-4 font-semibold">Confidence</th>
            <th className="py-2 font-semibold">QR domain</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((row) => (
            <tr key={row.id} className="border-b border-line/70 last:border-0">
              <td className="py-2.5 pr-4 whitespace-nowrap text-ink-soft">{formatWhen(row.created_at)}</td>
              {showUser && (
                <td className="py-2.5 pr-4 text-ink">{row.profiles?.email || row.user_id}</td>
              )}
              <td className="py-2.5 pr-4 font-mono text-xs uppercase">{row.doc_type}</td>
              <td className="py-2.5 pr-4 text-ink max-w-[16rem] truncate" title={row.filename || ""}>
                {row.filename || "—"}
              </td>
              <td className="py-2.5 pr-4"><VerdictPill verdict={row.verdict} /></td>
              <td className="py-2.5 pr-4 font-mono text-xs">{row.confidence}%</td>
              <td className="py-2.5 font-mono text-xs text-ink-soft">{row.qr_domain || "—"}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
