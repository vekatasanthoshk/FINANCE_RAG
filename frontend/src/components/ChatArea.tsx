"use client";
import { useState } from 'react';
import { motion, AnimatePresence } from 'framer-motion';
import { Send, Bot, User } from 'lucide-react';

type Message = {
  role: 'AI' | 'U';
  content: string;
};

export default function ChatArea() {
  const [messages, setMessages] = useState<Message[]>([
    { role: 'AI', content: "Hello! I am your Financial RAG assistant. Upload a PDF in the sidebar and ask me questions about it." }
  ]);
  const [input, setInput] = useState("");
  const [isLoading, setIsLoading] = useState(false);

  const handleSend = async () => {
    if (!input.trim()) return;
    
    const userMessage = input;
    setInput("");
    setMessages(prev => [...prev, { role: 'U', content: userMessage }]);
    setIsLoading(true);

    try {
      const res = await fetch("http://localhost:8000/query", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ query: userMessage })
      });
      const data = await res.json();
      setMessages(prev => [...prev, { role: 'AI', content: data.response || "Error getting response" }]);
    } catch (e) {
      setMessages(prev => [...prev, { role: 'AI', content: "Failed to connect to the backend API." }]);
    } finally {
      setIsLoading(false);
    }
  };

  // Basic regex to highlight citations [Source: ...]
  const renderContent = (content: string) => {
    const parts = content.split(/(\[Source:.*?\])/g);
    return parts.map((part, i) => {
      if (part.startsWith("[Source:")) {
        return <span key={i} className="text-xs bg-cyan-900/50 border border-cyan-500/30 text-cyan-300 px-1.5 py-0.5 rounded ml-1 cursor-pointer hover:bg-cyan-800/50 transition-colors shadow-[0_0_8px_rgba(34,211,238,0.2)]">{part}</span>;
      }
      return <span key={i}>{part}</span>;
    });
  };

  return (
    <div className="flex-1 flex flex-col bg-transparent relative z-10">
      <div className="flex-1 overflow-y-auto p-6 space-y-6 scrollbar-thin scrollbar-thumb-white/10">
        <AnimatePresence>
          {messages.map((msg, idx) => (
            <motion.div 
              initial={{ opacity: 0, y: 10, scale: 0.95 }}
              animate={{ opacity: 1, y: 0, scale: 1 }}
              key={idx} 
              className={`flex gap-4 ${msg.role === 'U' ? 'flex-row-reverse' : ''}`}
            >
              <div className={`w-8 h-8 rounded-full flex items-center justify-center flex-shrink-0 shadow-lg ${msg.role === 'AI' ? 'bg-cyan-500/20 text-cyan-400 border border-cyan-500/50' : 'bg-indigo-500/20 text-indigo-400 border border-indigo-500/50'}`}>
                {msg.role === 'AI' ? <Bot className="w-4 h-4" /> : <User className="w-4 h-4" />}
              </div>
              <div className={`flex flex-col gap-1 ${msg.role === 'U' ? 'items-end' : ''}`}>
                <div className={`p-4 rounded-2xl max-w-2xl backdrop-blur-md shadow-xl leading-relaxed ${msg.role === 'U' ? 'bg-indigo-600/40 border border-indigo-500/30 text-white rounded-tr-none' : 'bg-gray-800/60 border border-white/10 text-gray-200 rounded-tl-none whitespace-pre-wrap'}`}>
                  {renderContent(msg.content)}
                </div>
              </div>
            </motion.div>
          ))}
          {isLoading && (
            <motion.div 
              initial={{ opacity: 0, y: 10 }}
              animate={{ opacity: 1, y: 0 }}
              className="flex gap-4"
            >
               <div className="w-8 h-8 rounded-full bg-cyan-500/20 text-cyan-400 border border-cyan-500/50 flex items-center justify-center flex-shrink-0">
                <Bot className="w-4 h-4" />
              </div>
              <div className="bg-gray-800/60 border border-white/10 p-4 rounded-2xl rounded-tl-none text-cyan-400/70 backdrop-blur-md flex items-center gap-2">
                <div className="w-1.5 h-1.5 bg-cyan-400 rounded-full animate-bounce"></div>
                <div className="w-1.5 h-1.5 bg-cyan-400 rounded-full animate-bounce" style={{ animationDelay: '0.2s' }}></div>
                <div className="w-1.5 h-1.5 bg-cyan-400 rounded-full animate-bounce" style={{ animationDelay: '0.4s' }}></div>
              </div>
            </motion.div>
          )}
        </AnimatePresence>
      </div>

      <div className="p-6">
        <div className="relative max-w-4xl mx-auto">
          <input 
            type="text" 
            value={input}
            onChange={(e) => setInput(e.target.value)}
            onKeyDown={(e) => e.key === 'Enter' && handleSend()}
            placeholder="Ask a question about your documents..." 
            className="w-full bg-gray-900/60 border border-white/20 text-white rounded-2xl py-4 pl-6 pr-14 focus:outline-none focus:ring-2 focus:ring-cyan-500 focus:border-transparent transition-all shadow-2xl backdrop-blur-xl placeholder-gray-400"
          />
          <button 
            onClick={handleSend}
            disabled={isLoading}
            className="absolute right-2 top-2 bottom-2 bg-gradient-to-r from-cyan-600 to-blue-600 hover:from-cyan-500 hover:to-blue-500 text-white rounded-xl w-10 h-10 flex items-center justify-center transition-all disabled:opacity-50 shadow-lg"
          >
            <Send className="w-4 h-4" />
          </button>
        </div>
      </div>
    </div>
  );
}
