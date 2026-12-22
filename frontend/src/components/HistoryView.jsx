import { useCallback, useEffect, useState } from "react";
import { fetchMyHistory } from "../lib/api";
import HistoryTable from "./HistoryTable";

const PAGE = 25;

export default function HistoryView({ active }) {
  const [rows, setRows] = useState([]);
  const [offset, setOffset] = useState(0);
  const [state, setState] = useState("loading"); // loading | ready | error
  const [message, setMessage] = useState("");

  const load = useCallback((nextOffset, signal) => {
    setState("loading");
    fetchMyHistory({ limit: PAGE, offset: nextOffset }, { signal })
      .then((data) => {
        setRows(data);
        setOffset(nextOffset);
        setState("ready");
      })
      .catch((err) => {
        if (err?.name === "AbortError") return;
        setMessage(
          err?.status === 503
            ? "History isn't set up on the server yet."
            : "Couldn't load your history."
        );
        setState("error");
      });
  }, []);

  // Refetch every time the tab is opened so new verifications appear.
  useEffect(() => {
    if (!active) return undefined;
    const controller = new AbortController();
    load(0, controller.signal);
    return () => controller.abort();
  }, [active, load]);

  return (
    <section aria-label="My history" className="bg-white border border-line rounded-lg p-6">
      <div className="flex items-baseline justify-between gap-3 mb-4 flex-wrap">
        <h2 className="font-display text-lg font-semibold text-ink">My History</h2>
        <button
          type="button"
          onClick={() => load(offset)}
          disabled={state === "loading"}
          className="text-xs font-semibold text-accent hover:text-accent-hover disabled:opacity-50 cursor-pointer"
        >
          Refresh
        </button>
      </div>

      {state === "error" ? (
        <p role="alert" className="text-sm text-seal">{message}</p>
      ) : state === "loading" && !rows.length ? (
        <p className="text-sm text-ink-soft py-8 text-center">Loading…</p>
      ) : (
        <HistoryTable rows={rows} />
      )}

      <div className="flex justify-between mt-4">
        <button
          type="button"
          disabled={offset === 0 || state === "loading"}
          onClick={() => load(Math.max(0, offset - PAGE))}
          className="text-xs font-semibold text-ink-soft disabled:opacity-40 cursor-pointer"
        >
          ← Newer
        </button>
        <button
          type="button"
          disabled={rows.length < PAGE || state === "loading"}
          onClick={() => load(offset + PAGE)}
          className="text-xs font-semibold text-ink-soft disabled:opacity-40 cursor-pointer"
        >
          Older →
        </button>
      </div>
    </section>
  );
}
