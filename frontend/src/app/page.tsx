"use client";

import { useState, useRef, useEffect, useCallback, DragEvent } from "react";

const API = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

interface Source {
  id: string;
  filename: string;
  page: number | null;
  citation: string;
  snippet: string;
  score: number;
}

interface ToolStep {
  tool: string;
  input: Record<string, unknown>;
  done: boolean;
}

interface Message {
  id: string;
  role: "user" | "ai";
  content: string;
  messageId?: string; // backend id, used for feedback
  sources?: Source[];
  steps?: ToolStep[];
  feedback?: 1 | -1;
  streaming?: boolean;
}

interface Doc {
  id: string;
  filename: string;
  pages: number;
  chunks: number;
  workspace: string;
}

interface Session {
  id: string;
  title: string;
  workspace: string;
}

interface Metrics {
  total_queries: number;
  blocked_queries: number;
  pii_redactions: number;
  avg_latency_ms: number;
  thumbs_up: number;
  thumbs_down: number;
  tool_usage: Record<string, number>;
}

const WELCOME: Message = {
  id: "welcome",
  role: "ai",
  content:
    "Hello! I am your Financial AI Assistant. Upload financial documents (PDF, TXT, MD) on the left and ask me about them. I can search your documents, compute growth rates and ratios exactly, and remember the conversation for follow-up questions.",
};

const TOOL_LABELS: Record<string, string> = {
  search_financial_documents: "Searching documents",
  calculator: "Calculating",
  list_documents: "Listing documents",
  web_search: "Searching the web",
};

/** Render text with [Source: ...] citations highlighted and **bold** support. */
function RichText({ text }: { text: string }) {
  return (
    <>
      {text.split("\n").map((line, li) => (
        <span key={li}>
          {line.split(/(\[Source:[^\]]+\]|\*\*[^*]+\*\*)/g).map((part, pi) => {
            if (part.startsWith("[Source:")) return <span key={pi} className="citation">{part.slice(9, -1).trim()}</span>;
            if (part.startsWith("**") && part.endsWith("**")) return <strong key={pi}>{part.slice(2, -2)}</strong>;
            return <span key={pi}>{part}</span>;
          })}
          <br />
        </span>
      ))}
    </>
  );
}

export default function Home() {
  const [messages, setMessages] = useState<Message[]>([WELCOME]);
  const [inputValue, setInputValue] = useState("");
  const [isUploading, setIsUploading] = useState(false);
  const [isLoading, setIsLoading] = useState(false);
  const [isDragging, setIsDragging] = useState(false);
  const [docs, setDocs] = useState<Doc[]>([]);
  const [sessions, setSessions] = useState<Session[]>([]);
  const [sessionId, setSessionId] = useState<string | null>(null);
  const [workspace, setWorkspace] = useState("default");
  const [workspaces, setWorkspaces] = useState<string[]>(["default"]);
  const [mode, setMode] = useState<"agent" | "rag">("agent");
  const [metrics, setMetrics] = useState<Metrics | null>(null);

  const messagesEndRef = useRef<HTMLDivElement>(null);
  const fileInputRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages]);

  const refreshDocs = useCallback(
    () =>
      Promise.all([
        fetch(`${API}/documents?workspace=${encodeURIComponent(workspace)}`).then((r) => r.json()),
        fetch(`${API}/workspaces`).then((r) => r.json()),
      ])
        .then(([d, w]) => {
          setDocs(d.documents ?? []);
          setWorkspaces(Array.from(new Set([...(w.workspaces ?? []), workspace])));
        })
        .catch(() => {
          /* backend offline */
        }),
    [workspace]
  );

  const refreshSessions = useCallback(
    () =>
      fetch(`${API}/sessions`)
        .then((r) => r.json())
        .then((data) => setSessions(data.sessions ?? []))
        .catch(() => {
          /* backend offline */
        }),
    []
  );

  useEffect(() => {
    const t = setTimeout(refreshDocs, 0);
    return () => clearTimeout(t);
  }, [refreshDocs]);

  useEffect(() => {
    const fetchMetrics = () =>
      fetch(`${API}/metrics`)
        .then((res) => (res.ok ? res.json() : null))
        .then((data) => data && setMetrics(data))
        .catch(() => {
          /* backend offline */
        });
    const first = setTimeout(() => {
      refreshSessions();
      fetchMetrics();
    }, 0);
    const interval = setInterval(fetchMetrics, 5000);
    return () => {
      clearTimeout(first);
      clearInterval(interval);
    };
  }, [refreshSessions]);

  const addAi = (content: string) =>
    setMessages((prev) => [...prev, { id: crypto.randomUUID(), role: "ai", content }]);

  // ---------------- Documents ----------------

  const uploadFile = async (file: File) => {
    if (!/\.(pdf|txt|md)$/i.test(file.name)) {
      alert("Supported file types: PDF, TXT, MD");
      return;
    }
    setIsUploading(true);
    const formData = new FormData();
    formData.append("file", file);
    formData.append("workspace", workspace);
    try {
      const res = await fetch(`${API}/ingest`, { method: "POST", body: formData });
      const data = await res.json();
      if (res.ok) {
        addAi(
          data.duplicate
            ? `**${file.name}** is already in this workspace.`
            : `Document **${file.name}** ingested (${data.pages} pages, ${data.chunks} chunks). You can now ask questions about it.`
        );
        refreshDocs();
      } else {
        alert(`Upload failed: ${data.detail}`);
      }
    } catch {
      alert(`Failed to connect to the backend at ${API}.`);
    } finally {
      setIsUploading(false);
    }
  };

  const deleteDoc = async (doc: Doc) => {
    if (!confirm(`Remove ${doc.filename} from the knowledge base?`)) return;
    await fetch(`${API}/documents/${doc.id}`, { method: "DELETE" });
    refreshDocs();
  };

  const handleDrop = async (e: DragEvent<HTMLDivElement>) => {
    e.preventDefault();
    setIsDragging(false);
    for (const file of Array.from(e.dataTransfer.files)) await uploadFile(file);
  };

  const handleFileSelect = async (e: React.ChangeEvent<HTMLInputElement>) => {
    for (const file of Array.from(e.target.files ?? [])) await uploadFile(file);
    if (fileInputRef.current) fileInputRef.current.value = "";
  };

  // ---------------- Sessions ----------------

  const newChat = () => {
    setSessionId(null);
    setMessages([WELCOME]);
  };

  const openSession = async (s: Session) => {
    const data = await fetch(`${API}/sessions/${s.id}`).then((r) => r.json());
    setSessionId(s.id);
    setWorkspace(s.workspace);
    setMessages([
      WELCOME,
      ...data.messages.map((m: { id: string; role: string; content: string; metadata: { sources?: Source[] } }) => ({
        id: m.id,
        messageId: m.role === "assistant" ? m.id : undefined,
        role: m.role === "user" ? "user" : "ai",
        content: m.content,
        sources: m.metadata?.sources,
      })),
    ]);
  };

  // ---------------- Chat ----------------

  const updateMsg = (id: string, fn: (m: Message) => Message) =>
    setMessages((prev) => prev.map((m) => (m.id === id ? fn(m) : m)));

  const handleSendMessage = async (e?: React.FormEvent) => {
    e?.preventDefault();
    const query = inputValue.trim();
    if (!query || isLoading) return;

    const aiId = crypto.randomUUID();
    setMessages((prev) => [
      ...prev,
      { id: crypto.randomUUID(), role: "user", content: query },
      { id: aiId, role: "ai", content: "", steps: [], streaming: true },
    ]);
    setInputValue("");
    setIsLoading(true);

    try {
      const res = await fetch(`${API}/query/stream`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ query, session_id: sessionId, workspace, mode }),
      });
      if (!res.ok || !res.body) throw new Error(`HTTP ${res.status}`);

      const reader = res.body.getReader();
      const decoder = new TextDecoder();
      let buffer = "";
      for (;;) {
        const { done, value } = await reader.read();
        if (done) break;
        buffer += decoder.decode(value, { stream: true });
        const events = buffer.split("\n\n");
        buffer = events.pop() ?? "";
        for (const raw of events) {
          if (!raw.startsWith("data: ")) continue;
          const ev = JSON.parse(raw.slice(6));
          switch (ev.type) {
            case "session":
              setSessionId(ev.session_id);
              break;
            case "tool_start":
              // Text streamed before a tool call is model "thinking aloud"; drop it.
              updateMsg(aiId, (m) => ({ ...m, content: "", steps: [...(m.steps ?? []), { tool: ev.tool, input: ev.input, done: false }] }));
              break;
            case "tool_end":
              updateMsg(aiId, (m) => {
                const steps = [...(m.steps ?? [])];
                const idx = steps.map((s) => s.tool).lastIndexOf(ev.tool);
                if (idx >= 0) steps[idx] = { ...steps[idx], done: true };
                return { ...m, steps };
              });
              break;
            case "token":
              updateMsg(aiId, (m) => ({ ...m, content: m.content + ev.text }));
              break;
            case "final":
              // Final answer is authoritative (output policy may have redacted it).
              updateMsg(aiId, (m) => ({ ...m, content: ev.answer, sources: ev.sources, messageId: ev.message_id, streaming: false }));
              break;
            case "error":
              updateMsg(aiId, (m) => ({ ...m, content: `Error: ${ev.message}`, streaming: false }));
              break;
          }
        }
      }
      refreshSessions();
    } catch (err) {
      console.error(err);
      updateMsg(aiId, (m) => ({ ...m, content: `Error: could not reach the backend at ${API}.`, streaming: false }));
    } finally {
      updateMsg(aiId, (m) => ({ ...m, streaming: false }));
      setIsLoading(false);
    }
  };

  const sendFeedback = async (msg: Message, rating: 1 | -1) => {
    if (!msg.messageId || !sessionId) return;
    updateMsg(msg.id, (m) => ({ ...m, feedback: rating }));
    await fetch(`${API}/feedback`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ message_id: msg.messageId, session_id: sessionId, rating }),
    });
  };

  const addWorkspace = () => {
    const name = prompt("New workspace name (a separate knowledge base):")?.trim();
    if (name) {
      setWorkspace(name);
      newChat();
    }
  };

  return (
    <div className="container">
      <header className="header">
        <h1>
          <span>▲</span> Finance RAG
        </h1>
        <div className="header-controls">
          <label>
            Workspace
            <select value={workspace} onChange={(e) => { setWorkspace(e.target.value); newChat(); }}>
              {workspaces.map((w) => <option key={w} value={w}>{w}</option>)}
            </select>
          </label>
          <button className="ghost-btn" onClick={addWorkspace} title="New workspace">+</button>
          <label>
            Mode
            <select value={mode} onChange={(e) => setMode(e.target.value as "agent" | "rag")}>
              <option value="agent">Agent (tools)</option>
              <option value="rag">Classic RAG</option>
            </select>
          </label>
          <button className="ghost-btn" onClick={newChat}>New chat</button>
        </div>
      </header>

      <main className="main-content">
        <aside className="sidebar">
          <input type="file" accept=".pdf,.txt,.md" multiple ref={fileInputRef} onChange={handleFileSelect} style={{ display: "none" }} />

          <div
            className={`upload-zone ${isDragging ? "drag-active" : ""}`}
            onDragOver={(e) => { e.preventDefault(); setIsDragging(true); }}
            onDragLeave={(e) => { e.preventDefault(); setIsDragging(false); }}
            onDrop={handleDrop}
            onClick={() => fileInputRef.current?.click()}
          >
            <div className="upload-icon">📄</div>
            <h3>Upload Knowledge Base</h3>
            <p>Drag & drop PDF / TXT / MD files</p>
            <button className="upload-btn" disabled={isUploading}>{isUploading ? "Ingesting..." : "Browse Files"}</button>
          </div>

          <div className="sidebar-section">
            <h4 className="section-title">Documents in “{workspace}” ({docs.length})</h4>
            {docs.length === 0 ? (
              <p className="muted-italic">No documents uploaded yet.</p>
            ) : (
              <ul className="doc-list">
                {docs.map((d) => (
                  <li key={d.id} className="doc-item" title={`${d.pages} pages · ${d.chunks} chunks`}>
                    <span className="doc-icon">📑</span>
                    <span className="truncate">{d.filename}</span>
                    <button className="icon-btn" onClick={() => deleteDoc(d)} title="Delete">✕</button>
                  </li>
                ))}
              </ul>
            )}

            <h4 className="section-title" style={{ marginTop: "1rem" }}>Recent chats</h4>
            {sessions.length === 0 ? (
              <p className="muted-italic">No conversations yet.</p>
            ) : (
              <ul className="doc-list">
                {sessions.slice(0, 15).map((s) => (
                  <li key={s.id} className={`doc-item clickable ${s.id === sessionId ? "active" : ""}`} onClick={() => openSession(s)}>
                    <span className="doc-icon">💬</span>
                    <span className="truncate">{s.title}</span>
                  </li>
                ))}
              </ul>
            )}
          </div>

          {metrics && (
            <div className="metrics-panel">
              <h4 className="section-title">Pipeline Metrics</h4>
              <div className="metric"><span>Queries Processed</span><span className="metric-value">{metrics.total_queries}</span></div>
              <div className="metric"><span>Threats Blocked</span><span className="metric-value">{metrics.blocked_queries}</span></div>
              <div className="metric"><span>PII Entities Redacted</span><span className="metric-value">{metrics.pii_redactions}</span></div>
              <div className="metric"><span>Avg Latency</span><span className="metric-value">{metrics.avg_latency_ms}ms</span></div>
              <div className="metric"><span>Feedback</span><span className="metric-value">👍 {metrics.thumbs_up} · 👎 {metrics.thumbs_down}</span></div>
            </div>
          )}
        </aside>

        <section className="chat-area">
          <div className="messages">
            {messages.map((msg) => (
              <div key={msg.id} className={`message ${msg.role}`}>
                <div className={`avatar ${msg.role}`}>{msg.role === "ai" ? "AI" : "U"}</div>
                <div className="message-body">
                  {msg.steps && msg.steps.length > 0 && (
                    <ul className="tool-steps">
                      {msg.steps.map((s, i) => (
                        <li key={i} className={s.done ? "done" : "running"}>
                          <span className="step-dot" />
                          {TOOL_LABELS[s.tool] ?? s.tool}
                          {s.input && Object.values(s.input)[0] ? <code>{String(Object.values(s.input)[0])}</code> : null}
                        </li>
                      ))}
                    </ul>
                  )}

                  <div className="message-content">
                    {msg.content ? (
                      <RichText text={msg.content} />
                    ) : msg.streaming ? (
                      <div className="loading-dots"><span></span><span></span><span></span></div>
                    ) : null}
                  </div>

                  {msg.sources && msg.sources.length > 0 && (
                    <details className="sources">
                      <summary>{msg.sources.length} source{msg.sources.length > 1 ? "s" : ""}</summary>
                      <ul>
                        {msg.sources.map((s) => (
                          <li key={s.id}>
                            <div className="source-title">{s.citation}</div>
                            <div className="source-snippet">{s.snippet}</div>
                          </li>
                        ))}
                      </ul>
                    </details>
                  )}

                  {msg.role === "ai" && msg.messageId && !msg.streaming && (
                    <div className="feedback">
                      <button className={msg.feedback === 1 ? "selected" : ""} onClick={() => sendFeedback(msg, 1)} title="Helpful">👍</button>
                      <button className={msg.feedback === -1 ? "selected" : ""} onClick={() => sendFeedback(msg, -1)} title="Not helpful">👎</button>
                    </div>
                  )}
                </div>
              </div>
            ))}
            <div ref={messagesEndRef} />
          </div>

          <div className="input-area">
            <form className="input-form" onSubmit={handleSendMessage}>
              <textarea
                className="chat-input"
                placeholder="Ask about your financial documents, e.g. “How did revenue grow vs last year?”"
                value={inputValue}
                onChange={(e) => setInputValue(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === "Enter" && !e.shiftKey) {
                    e.preventDefault();
                    handleSendMessage();
                  }
                }}
                rows={1}
                disabled={isLoading}
              />
              <button type="submit" className="send-btn" disabled={!inputValue.trim() || isLoading} title="Send">
                <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
                  <line x1="22" y1="2" x2="11" y2="13"></line>
                  <polygon points="22 2 15 22 11 13 2 9 22 2"></polygon>
                </svg>
              </button>
            </form>
          </div>
        </section>
      </main>
    </div>
  );
}
