import { useEffect, useRef, useState } from "react";
import {
  AlertTriangle, Bot, CheckCircle2, ChevronDown, ChevronRight, CircleHelp, Info, Loader2, RotateCcw, Search, Send,
  ShieldCheck, ShieldQuestion, User, Wrench, XCircle,
} from "lucide-react";
import { api } from "../api";
import type { ChatResponse, Severity } from "../types";
import { cell, evidenceValue, label } from "../format";
import ChartRenderer from "./ChartRenderer";

type Msg = { role: "user"; text: string } | { role: "assistant"; data: ChatResponse } | { role: "error"; text: string };

const EXAMPLES = [
  "Why did I spend more money this month?",
  "Which category consumes most of my income?",
  "Compare November and December",
  "Show my top five merchants",
  "Am I spending more on weekends?",
  "Identify unusual transactions",
  "Find recurring payments",
  "How much am I spending on subscriptions?",
  "Show my largest transactions",
  "Which expenses can I potentially reduce?",
];

const SEVERITY: Record<Severity, string> = {
  high: "border-l-red-500 bg-red-50/40",
  medium: "border-l-amber-500 bg-amber-50/40",
  low: "border-l-blue-500 bg-blue-50/30",
  info: "border-l-slate-400 bg-slate-50",
};

const STATUS_BADGE: Record<string, { cls: string; icon: typeof CheckCircle2; text: string }> = {
  completed: { cls: "bg-emerald-50 text-emerald-700", icon: CheckCircle2, text: "Completed" },
  partial: { cls: "bg-amber-50 text-amber-700", icon: AlertTriangle, text: "Partial" },
  needs_clarification: { cls: "bg-blue-50 text-blue-700", icon: CircleHelp, text: "Needs clarification" },
  unable_to_answer: { cls: "bg-red-50 text-red-700", icon: XCircle, text: "Unable to answer" },
};

const LLM_DECISION_TEXT: Record<string, string> = {
  tool_call: "decided to call tools",
  final_response: "wrote the final answer",
  clarification: "asked a clarifying question",
  unable_to_answer: "could not answer",
  malformed_response: "returned an invalid answer (retrying)",
  refusal: "declined",
  limit_reached: "hit a limit",
};

function Trace({ data }: { data: ChatResponse }) {
  const [open, setOpen] = useState(true);
  return (
    <div className="mt-3 rounded-lg border border-slate-200 bg-slate-50/60 text-xs">
      <button className="flex w-full items-center gap-1.5 px-3 py-2 text-slate-600" onClick={() => setOpen(!open)}>
        {open ? <ChevronDown size={14} /> : <ChevronRight size={14} />}
        <Search size={13} /> Reasoning chain · {data.iterations} LLM iterations · {data.tool_calls} tool calls · {(data.duration_ms / 1000).toFixed(1)}s · {data.model}
      </button>
      {open && (
        <ol className="space-y-1 border-t border-slate-200 px-3 py-2">
          {data.trace.map((t) => (
            <li key={t.step} className="flex gap-2">
              <span className="w-6 shrink-0 text-slate-400">#{t.step}</span>
              {t.kind === "llm" ? (
                <span className="text-slate-600">
                  <Bot size={12} className="mr-1 inline" />LLM call {t.iteration} → <b>{LLM_DECISION_TEXT[t.decision ?? ""] ?? t.decision}</b>
                  {t.summary && <span className="text-slate-400"> · {t.summary}</span>} <span className="text-slate-400">({t.duration_ms} ms)</span>
                </span>
              ) : (
                <div className="min-w-0 flex-1 rounded-md border border-slate-200 bg-white px-2 py-1.5">
                  <div>
                    <Wrench size={12} className="mr-1 inline" />
                    <code className="font-semibold">{t.tool_name}</code> <span className="text-slate-400">{t.execution_id}</span>{" "}
                    <span className={t.status === "success" ? "text-emerald-700" : "text-red-600"}>{t.status}</span>
                    {t.error && <span className="text-red-600"> · {t.error.code}</span>}
                    <span className="text-slate-400"> ({t.duration_ms} ms)</span>
                  </div>
                  {t.reason && <p className="mt-0.5 italic text-slate-600">Why: {t.reason}</p>}
                  {t.error && <p className="mt-0.5 text-red-600">{t.error.message}</p>}
                  <details className="mt-1">
                    <summary className="cursor-pointer text-slate-500">Arguments</summary>
                    <pre className="mt-1 max-h-48 overflow-auto rounded bg-slate-50 p-2 text-[11px] text-slate-700">{JSON.stringify(t.arguments, null, 2)}</pre>
                  </details>
                  {t.result != null && (
                    <details className="mt-1">
                      <summary className="cursor-pointer text-slate-500">Result{t.summary ? ` → ${t.summary}` : ""}</summary>
                      <pre className="mt-1 max-h-64 overflow-auto rounded bg-slate-50 p-2 text-[11px] text-slate-700">{JSON.stringify(t.result, null, 2)}</pre>
                    </details>
                  )}
                </div>
              )}
            </li>
          ))}
        </ol>
      )}
    </div>
  );
}

function AssistantMessage({ data, onAsk }: { data: ChatResponse; onAsk: (q: string) => void }) {
  const badge = STATUS_BADGE[data.status];
  return (
    <div className="space-y-3">
      <div className="flex items-center gap-2">
        <span className={`inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-[11px] font-medium ${badge.cls}`}><badge.icon size={12} />{badge.text}</span>
        <span className="text-[11px] text-slate-400">{label(data.response_type)}</span>
      </div>
      <p className="text-[15px] leading-relaxed text-slate-800">{data.summary}</p>
      {data.clarification_question && <p className="rounded-lg bg-blue-50 p-3 text-sm text-blue-800">{data.clarification_question}</p>}

      {data.insights.length > 0 && (
        <div className="grid gap-2 md:grid-cols-2">
          {data.insights.map((ins, i) => (
            <div key={i} className={`rounded-lg border border-l-4 border-slate-200 p-3 ${SEVERITY[ins.severity]}`}>
              <div className="flex items-start justify-between gap-2">
                <h4 className="text-sm font-semibold">{ins.title}</h4>
                <span className="text-[10px] uppercase tracking-wide text-slate-500">{ins.severity}</span>
              </div>
              <p className="mt-0.5 text-sm text-slate-600">{ins.description}</p>
              {ins.evidence.length > 0 && (
                <div className="mt-2 flex flex-wrap gap-1.5">
                  {ins.evidence.map((e, j) => (
                    <span key={j} className="inline-flex items-center gap-1 rounded-md border border-slate-200 bg-white px-2 py-0.5 text-[11px]"
                      title={`Source: ${e.source_tool}${e.verified ? " · value verified against tool output" : " · could not be verified against tool output"}`}>
                      {e.verified ? <ShieldCheck size={12} className="text-emerald-600" /> : <ShieldQuestion size={12} className="text-amber-600" />}
                      <span className="text-slate-500">{e.metric}:</span> <b className="tabular-nums">{evidenceValue(e.value, e.unit)}</b>
                    </span>
                  ))}
                </div>
              )}
            </div>
          ))}
        </div>
      )}

      {data.charts.length > 0 && (
        <div className={`grid gap-3 ${data.charts.length > 1 ? "lg:grid-cols-2" : ""}`}>
          {data.charts.map((c) => <ChartRenderer key={c.spec.chart_id} chart={c} height={260} />)}
        </div>
      )}

      {data.tables.map((t) => (
        <div key={t.table_id} className="card overflow-hidden">
          <p className="border-b border-slate-100 px-3 py-2 text-sm font-semibold">{t.title} <span className="font-normal text-slate-400">({t.rows.length} of {t.total_rows})</span></p>
          <div className="max-h-72 overflow-auto">
            <table className="w-full text-xs">
              <thead className="sticky top-0 bg-slate-50 text-left text-slate-500"><tr>{t.columns.map((c) => <th key={c} className="px-3 py-1.5 font-medium">{t.column_labels?.[c] ?? label(c)}</th>)}</tr></thead>
              <tbody>{t.rows.map((r, i) => <tr key={i} className="border-t border-slate-100">{t.columns.map((c) => <td key={c} className="px-3 py-1.5">{cell(r[c], c)}</td>)}</tr>)}</tbody>
            </table>
          </div>
        </div>
      ))}

      {data.limitations.length > 0 && (
        <div className="rounded-lg bg-slate-50 p-3 text-xs text-slate-600">
          <p className="mb-1 flex items-center gap-1 font-medium"><Info size={13} /> Limitations</p>
          <ul className="list-disc pl-5">{data.limitations.map((l, i) => <li key={i}>{l}</li>)}</ul>
        </div>
      )}

      {data.follow_up_questions.length > 0 && (
        <div className="flex flex-wrap gap-1.5">
          {data.follow_up_questions.map((q) => (
            <button key={q} onClick={() => onAsk(q)} className="rounded-full border border-slate-200 bg-white px-3 py-1 text-xs text-slate-700 hover:bg-slate-50">{q}</button>
          ))}
        </div>
      )}
      <Trace data={data} />
    </div>
  );
}

export default function ChatPage({ hasData, llmConfigured, keyEnv }: { hasData: boolean; llmConfigured: boolean; keyEnv: string }) {
  const [messages, setMessages] = useState<Msg[]>([]);
  const [conversationId, setConversationId] = useState<string | null>(null);
  const [input, setInput] = useState("");
  const [busy, setBusy] = useState(false);
  const endRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, busy]);

  const ask = async (q: string) => {
    const text = q.trim();
    if (!text || busy) return;
    setInput("");
    setMessages((m) => [...m, { role: "user", text }]);
    setBusy(true);
    try {
      const data = await api.chat(text, conversationId);
      setConversationId(data.conversation_id);
      setMessages((m) => [...m, { role: "assistant", data }]);
    } catch (e) {
      setMessages((m) => [...m, { role: "error", text: (e as Error).message }]);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="mx-auto flex h-[calc(100vh-88px)] max-w-5xl flex-col">
      <div className="mb-3 flex items-center justify-between">
        <div>
          <h1 className="text-xl font-semibold">Expense Detective</h1>
          <p className="text-sm text-slate-500">Ask questions in plain language. The agent investigates with analytical tools and cites its evidence.</p>
        </div>
        {messages.length > 0 && (
          <button className="btn-ghost" onClick={() => { setMessages([]); setConversationId(null); }}><RotateCcw size={15} /> New conversation</button>
        )}
      </div>

      {!llmConfigured && (
        <div className="card mb-3 border-amber-200 bg-amber-50 p-3 text-sm text-amber-800">
          <AlertTriangle size={15} className="mr-1 inline" /> The backend has no <code>{keyEnv}</code>. Add it to <code>backend/.env</code> and restart the API to enable the agent.
        </div>
      )}
      {!hasData && <div className="card mb-3 border-amber-200 bg-amber-50 p-3 text-sm text-amber-800">Upload transactions first — the agent analyses only your data.</div>}

      <div className="flex-1 space-y-5 overflow-y-auto pr-1">
        {messages.length === 0 && (
          <div className="card p-6">
            <p className="mb-3 text-sm font-medium text-slate-700">Try asking:</p>
            <div className="flex flex-wrap gap-2">
              {EXAMPLES.map((q) => (
                <button key={q} disabled={busy} onClick={() => ask(q)} className="rounded-full border border-slate-200 bg-white px-3 py-1.5 text-sm hover:bg-slate-50">{q}</button>
              ))}
            </div>
          </div>
        )}
        {messages.map((m, i) => (
          <div key={i} className="flex gap-3">
            <div className={`mt-0.5 flex h-7 w-7 shrink-0 items-center justify-center rounded-full ${m.role === "user" ? "bg-slate-200" : "bg-slate-900 text-white"}`}>
              {m.role === "user" ? <User size={15} /> : <Bot size={15} />}
            </div>
            <div className="min-w-0 flex-1">
              {m.role === "user" && <p className="pt-1 text-[15px] font-medium">{m.text}</p>}
              {m.role === "error" && <p className="rounded-lg bg-red-50 p-3 text-sm text-red-700"><XCircle size={14} className="mr-1 inline" />{m.text}</p>}
              {m.role === "assistant" && <div className="card p-4"><AssistantMessage data={m.data} onAsk={ask} /></div>}
            </div>
          </div>
        ))}
        {busy && (
          <div className="flex items-center gap-2 pl-10 text-sm text-slate-500"><Loader2 size={15} className="animate-spin" /> Investigating — calling analytical tools…</div>
        )}
        <div ref={endRef} />
      </div>

      <form className="mt-3 flex gap-2" onSubmit={(e) => { e.preventDefault(); ask(input); }}>
        <input className="input flex-1 py-2.5 text-[15px]" placeholder="e.g. How much did I spend on food in December?" value={input}
          maxLength={2000} onChange={(e) => setInput(e.target.value)} disabled={busy} />
        <button className="btn-primary" disabled={busy || !input.trim()}><Send size={16} /> Ask</button>
      </form>
    </div>
  );
}
