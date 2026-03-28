import { useCallback, useEffect, useRef, useState } from "react";

type Role = "user" | "assistant" | "system";

interface ChatMessage {
  role: Role;
  content: string;
}

const STORAGE_BASE = "clitoapi_demo_base_url";
const STORAGE_KEY = "clitoapi_demo_api_key";
const STORAGE_MODEL = "clitoapi_demo_model";

const DEFAULT_BASE = "http://127.0.0.1:8765";

function normalizeBase(url: string): string {
  return url.replace(/\/$/, "");
}

export function App() {
  const [baseUrl, setBaseUrl] = useState(() => localStorage.getItem(STORAGE_BASE) || DEFAULT_BASE);
  const [apiKey, setApiKey] = useState(() => localStorage.getItem(STORAGE_KEY) || "");
  const [model, setModel] = useState(() => localStorage.getItem(STORAGE_MODEL) || "stub");
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [input, setInput] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [healthOk, setHealthOk] = useState<boolean | null>(null);
  const bottomRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    localStorage.setItem(STORAGE_BASE, baseUrl);
  }, [baseUrl]);
  useEffect(() => {
    localStorage.setItem(STORAGE_KEY, apiKey);
  }, [apiKey]);
  useEffect(() => {
    localStorage.setItem(STORAGE_MODEL, model);
  }, [model]);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, loading]);

  const checkHealth = useCallback(async () => {
    setError(null);
    try {
      const res = await fetch(`${normalizeBase(baseUrl)}/health`);
      setHealthOk(res.ok);
      if (!res.ok) setError(`Health check failed (${res.status})`);
    } catch {
      setHealthOk(false);
      setError("Cannot reach ClitoAPI — is the server running?");
    }
  }, [baseUrl]);

  useEffect(() => {
    void checkHealth();
  }, [checkHealth]);

  const send = async () => {
    const text = input.trim();
    if (!text || loading) return;

    const nextMessages: ChatMessage[] = [...messages, { role: "user", content: text }];
    setMessages(nextMessages);
    setInput("");
    setLoading(true);
    setError(null);

    const headers: Record<string, string> = { "Content-Type": "application/json" };
    if (apiKey.trim()) headers.Authorization = `Bearer ${apiKey.trim()}`;

    try {
      const res = await fetch(`${normalizeBase(baseUrl)}/v1/chat/completions`, {
        method: "POST",
        headers,
        body: JSON.stringify({
          model,
          messages: nextMessages.map((m) => ({ role: m.role, content: m.content })),
          stream: false,
        }),
      });

      const data = (await res.json()) as Record<string, unknown>;

      if (!res.ok) {
        const errObj = data.error as { message?: string } | undefined;
        const msg = errObj?.message ?? JSON.stringify(data);
        throw new Error(`${res.status}: ${msg}`);
      }

      const choices = data.choices as Array<{ message?: { content?: string } }> | undefined;
      const content = choices?.[0]?.message?.content ?? "";
      setMessages([...nextMessages, { role: "assistant", content }]);
    } catch (e) {
      const msg = e instanceof Error ? e.message : String(e);
      setError(msg);
      setMessages(nextMessages);
    } finally {
      setLoading(false);
    }
  };

  const clearChat = () => {
    setMessages([]);
    setError(null);
  };

  return (
    <div className="app">
      <header className="header">
        <div className="brand">
          <span className="logo">ClitoAPI</span>
          <span className="tag">chat demo</span>
        </div>
        <div className={`pill ${healthOk === true ? "ok" : healthOk === false ? "bad" : ""}`}>
          {healthOk === true ? "Server up" : healthOk === false ? "Server down" : "…"}
        </div>
      </header>

      <section className="settings">
        <label className="field">
          <span>API base URL</span>
          <input
            value={baseUrl}
            onChange={(e) => setBaseUrl(e.target.value)}
            placeholder={DEFAULT_BASE}
            spellCheck={false}
          />
        </label>
        <label className="field">
          <span>API key (optional)</span>
          <input
            type="password"
            value={apiKey}
            onChange={(e) => setApiKey(e.target.value)}
            placeholder="Bearer token if clitoapi serve --api-key …"
            autoComplete="off"
          />
        </label>
        <label className="field">
          <span>Model</span>
          <select value={model} onChange={(e) => setModel(e.target.value)}>
            <option value="stub">stub (no CLI)</option>
            <option value="codex-local">codex-local</option>
            <option value="claude-local">claude-local</option>
            <option value="clitoapi-balance">clitoapi-balance (Codex ⟷ Claude)</option>
          </select>
        </label>
        <div className="settings-actions">
          <button type="button" className="btn secondary" onClick={() => void checkHealth()}>
            Ping health
          </button>
          <button type="button" className="btn secondary" onClick={clearChat}>
            Clear chat
          </button>
        </div>
      </section>

      <main className="thread">
        {messages.length === 0 && !loading && (
          <p className="empty">
            Send a message to call <code>POST /v1/chat/completions</code>. Start ClitoAPI with{" "}
            <code>clitoapi serve --port 8765</code>, then try <strong>stub</strong> first.
          </p>
        )}
        {messages.map((m, i) => (
          <div key={i} className={`bubble ${m.role}`}>
            <span className="role">{m.role}</span>
            <pre className="text">{m.content}</pre>
          </div>
        ))}
        {loading && (
          <div className="bubble assistant loading">
            <span className="dots" aria-hidden>
              <span />
              <span />
              <span />
            </span>
            <span className="sr">Loading</span>
          </div>
        )}
        <div ref={bottomRef} />
      </main>

      {error && (
        <div className="banner error" role="alert">
          {error}
        </div>
      )}

      <footer className="composer">
        <textarea
          value={input}
          onChange={(e) => setInput(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter" && !e.shiftKey) {
              e.preventDefault();
              void send();
            }
          }}
          placeholder="Message… (Enter to send, Shift+Enter for newline)"
          rows={2}
          disabled={loading}
        />
        <button type="button" className="btn primary" disabled={loading || !input.trim()} onClick={() => void send()}>
          Send
        </button>
      </footer>
    </div>
  );
}
