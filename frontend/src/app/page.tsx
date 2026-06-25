"use client";

import { useState, useRef, useEffect, DragEvent } from "react";

interface Message {
  id: string;
  role: "user" | "ai";
  content: string;
}

interface Metrics {
  total_queries: number;
  blocked_queries: number;
  pii_redactions: number;
  avg_latency_ms: number;
}

export default function Home() {
  const [messages, setMessages] = useState<Message[]>([
    {
      id: "1",
      role: "ai",
      content: "Hello! I am your Financial AI Assistant. Upload your financial documents (PDFs) on the left, and ask me any questions about them.",
    },
  ]);
  const [inputValue, setInputValue] = useState("");
  const [isUploading, setIsUploading] = useState(false);
  const [isLoading, setIsLoading] = useState(false);
  const [isDragging, setIsDragging] = useState(false);
  const [uploadedFiles, setUploadedFiles] = useState<string[]>([]);
  const [metrics, setMetrics] = useState<Metrics>({
    total_queries: 0,
    blocked_queries: 0,
    pii_redactions: 0,
    avg_latency_ms: 0,
  });

  const messagesEndRef = useRef<HTMLDivElement>(null);
  const fileInputRef = useRef<HTMLInputElement>(null);

  const scrollToBottom = () => {
    messagesEndRef.current?.scrollIntoView({ behavior: "smooth" });
  };

  useEffect(() => {
    scrollToBottom();
  }, [messages]);

  // Fetch metrics periodically
  useEffect(() => {
    const fetchMetrics = async () => {
      try {
        const res = await fetch("http://localhost:8000/metrics");
        if (res.ok) {
          const data = await res.json();
          setMetrics(data);
        }
      } catch (err) {
        console.error("Could not fetch metrics", err);
      }
    };
    
    fetchMetrics();
    const interval = setInterval(fetchMetrics, 5000);
    return () => clearInterval(interval);
  }, []);

  const handleDragOver = (e: DragEvent<HTMLDivElement>) => {
    e.preventDefault();
    setIsDragging(true);
  };

  const handleDragLeave = (e: DragEvent<HTMLDivElement>) => {
    e.preventDefault();
    setIsDragging(false);
  };

  const handleDrop = async (e: DragEvent<HTMLDivElement>) => {
    e.preventDefault();
    setIsDragging(false);
    
    if (e.dataTransfer.files && e.dataTransfer.files.length > 0) {
      const file = e.dataTransfer.files[0];
      await uploadFile(file);
    }
  };

  const handleFileSelect = async (e: React.ChangeEvent<HTMLInputElement>) => {
    if (e.target.files && e.target.files.length > 0) {
      const file = e.target.files[0];
      await uploadFile(file);
    }
    // Reset file input
    if (fileInputRef.current) {
      fileInputRef.current.value = '';
    }
  };

  const uploadFile = async (file: File) => {
    if (file.type !== "application/pdf") {
      alert("Only PDF files are supported!");
      return;
    }

    setIsUploading(true);
    const formData = new FormData();
    formData.append("file", file);

    try {
      const res = await fetch("http://localhost:8000/ingest", {
        method: "POST",
        body: formData,
      });
      
      const data = await res.json();
      
      if (res.ok) {
        setUploadedFiles(prev => [...prev, file.name]);
        setMessages(prev => [...prev, {
          id: Date.now().toString(),
          role: "ai",
          content: `Document **${file.name}** successfully ingested! (${data.chunks_stored} chunks stored). You can now ask questions about it.`
        }]);
      } else {
        alert(`Upload failed: ${data.detail}`);
      }
    } catch (error) {
      console.error(error);
      alert("Failed to connect to the backend server. Make sure it is running on port 8000.");
    } finally {
      setIsUploading(false);
    }
  };

  const handleSendMessage = async (e?: React.FormEvent) => {
    e?.preventDefault();
    
    if (!inputValue.trim() || isLoading) return;
    
    const userMessage: Message = {
      id: Date.now().toString(),
      role: "user",
      content: inputValue.trim(),
    };
    
    setMessages(prev => [...prev, userMessage]);
    setInputValue("");
    setIsLoading(true);
    
    try {
      const res = await fetch("http://localhost:8000/query", {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
        },
        body: JSON.stringify({ query: userMessage.content }),
      });
      
      const data = await res.json();
      
      if (res.ok) {
        setMessages(prev => [...prev, {
          id: (Date.now() + 1).toString(),
          role: "ai",
          content: data.response
        }]);
      } else {
        setMessages(prev => [...prev, {
          id: (Date.now() + 1).toString(),
          role: "ai",
          content: `Error: ${data.detail || 'Something went wrong'}`
        }]);
      }
    } catch (error) {
      console.error(error);
      setMessages(prev => [...prev, {
        id: (Date.now() + 1).toString(),
        role: "ai",
        content: "Error: Could not connect to the backend server. Is it running on port 8000?"
      }]);
    } finally {
      setIsLoading(false);
    }
  };

  return (
    <div className="container">
      <header className="header">
        <h1>
          <span>▲</span> Finance RAG
        </h1>
      </header>

      <main className="main-content">
        <aside className="sidebar">
          <input 
            type="file" 
            accept=".pdf" 
            ref={fileInputRef} 
            onChange={handleFileSelect}
            style={{ display: 'none' }} 
          />
          
          <div 
            className={`upload-zone ${isDragging ? 'drag-active' : ''}`}
            onDragOver={handleDragOver}
            onDragLeave={handleDragLeave}
            onDrop={handleDrop}
            onClick={() => fileInputRef.current?.click()}
          >
            <div className="upload-icon">📄</div>
            <h3>Upload Knowledge Base</h3>
            <p>Drag & drop PDF files here</p>
            <button className="upload-btn" disabled={isUploading}>
              {isUploading ? "Ingesting..." : "Browse Files"}
            </button>
          </div>

          <div style={{ flex: 1, overflowY: 'auto' }}>
            <h4 style={{ color: 'var(--text-muted)', fontSize: '0.875rem', marginBottom: '0.5rem' }}>
              Uploaded Documents ({uploadedFiles.length})
            </h4>
            {uploadedFiles.length === 0 ? (
              <p style={{ color: 'var(--text-muted)', fontSize: '0.875rem', fontStyle: 'italic' }}>No documents uploaded yet.</p>
            ) : (
              <ul className="doc-list">
                {uploadedFiles.map((filename, i) => (
                  <li key={i} className="doc-item">
                    <span className="doc-icon">📑</span>
                    <span style={{ overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>{filename}</span>
                  </li>
                ))}
              </ul>
            )}
          </div>

          <div className="metrics-panel">
            <h4 style={{ color: 'var(--text-muted)', fontSize: '0.875rem', marginBottom: '0.5rem' }}>Pipeline Metrics</h4>
            <div className="metric">
              <span>Queries Processed</span>
              <span className="metric-value">{metrics.total_queries}</span>
            </div>
            <div className="metric">
              <span>Threats Blocked</span>
              <span className="metric-value">{metrics.blocked_queries}</span>
            </div>
            <div className="metric">
              <span>PII Entities Redacted</span>
              <span className="metric-value">{metrics.pii_redactions}</span>
            </div>
            <div className="metric">
              <span>Avg Latency</span>
              <span className="metric-value">{metrics.avg_latency_ms}ms</span>
            </div>
          </div>
        </aside>

        <section className="chat-area">
          <div className="messages">
            {messages.map((msg) => (
              <div key={msg.id} className={`message ${msg.role}`}>
                <div className={`avatar ${msg.role}`}>
                  {msg.role === "ai" ? "AI" : "U"}
                </div>
                <div className="message-content">
                  {msg.content.split("\n").map((line, i) => (
                    <span key={i}>
                      {line}
                      <br />
                    </span>
                  ))}
                </div>
              </div>
            ))}
            {isLoading && (
              <div className="message ai">
                <div className="avatar ai">AI</div>
                <div className="message-content">
                  <div className="loading-dots">
                    <span></span><span></span><span></span>
                  </div>
                </div>
              </div>
            )}
            <div ref={messagesEndRef} />
          </div>

          <div className="input-area">
            <form className="input-form" onSubmit={handleSendMessage}>
              <textarea
                className="chat-input"
                placeholder="Ask a question about the financial documents..."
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
              <button 
                type="submit" 
                className="send-btn" 
                disabled={!inputValue.trim() || isLoading}
                title="Send"
              >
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
