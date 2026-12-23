import { useCallback, useEffect, useState } from "react";
import { LayoutDashboard, MessageSquareText, ScanSearch, Upload } from "lucide-react";
import { api } from "./api";
import type { Health } from "./types";
import { setCurrency } from "./format";
import UploadPage from "./components/UploadPage";
import DashboardPage from "./components/DashboardPage";
import ChatPage from "./components/ChatPage";

type Page = "upload" | "dashboard" | "chat";

export default function App() {
  const [page, setPage] = useState<Page>("upload");
  const [health, setHealth] = useState<Health | null>(null);
  const [apiDown, setApiDown] = useState(false);
  const [refreshKey, setRefreshKey] = useState(0);

  const refresh = useCallback(() => {
    api.health()
      .then((h) => { setHealth(h); setCurrency(h.currency); setApiDown(false); })
      .catch(() => setApiDown(true));
  }, []);

  useEffect(() => {
    api.health()
      .then((h) => { setHealth(h); setCurrency(h.currency); if (h.transaction_count > 0) setPage("dashboard"); })
      .catch(() => setApiDown(true));
  }, []);

  const nav: { id: Page; label: string; icon: typeof Upload }[] = [
    { id: "upload", label: "Upload", icon: Upload },
    { id: "dashboard", label: "Dashboard", icon: LayoutDashboard },
    { id: "chat", label: "Ask the Detective", icon: MessageSquareText },
  ];

  return (
    <div className="min-h-screen">
      <header className="sticky top-0 z-10 border-b border-slate-200 bg-white/90 backdrop-blur">
        <div className="mx-auto flex h-14 max-w-7xl items-center gap-4 px-4">
          <div className="flex items-center gap-2 font-semibold"><ScanSearch size={20} /> <span className="hidden sm:inline">Personal Expense Detective</span></div>
          <nav className="ml-auto flex gap-1">
            {nav.map(({ id, label, icon: Icon }) => (
              <button key={id} onClick={() => setPage(id)}
                className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-sm ${page === id ? "bg-slate-900 text-white" : "text-slate-600 hover:bg-slate-100"}`}>
                <Icon size={15} /> <span className="hidden md:inline">{label}</span>
              </button>
            ))}
          </nav>
        </div>
      </header>
      <main className="px-4 py-5">
        {apiDown && (
          <div className="card mx-auto mb-4 max-w-3xl border-red-200 bg-red-50 p-3 text-sm text-red-700">
            Cannot reach the backend API at /api. Start it with <code>uvicorn app.main:app --reload</code> in the backend folder.
          </div>
        )}
        {page === "upload" && <UploadPage transactionCount={health?.transaction_count ?? 0} onImported={() => { refresh(); setRefreshKey((k) => k + 1); }} />}
        {page === "dashboard" && <DashboardPage refreshKey={refreshKey} goUpload={() => setPage("upload")} />}
        {page === "chat" && <ChatPage hasData={(health?.transaction_count ?? 0) > 0} llmConfigured={health?.llm_configured ?? false} keyEnv={health?.llm_key_env ?? "GEMINI_API_KEY"} />}
      </main>
    </div>
  );
}
