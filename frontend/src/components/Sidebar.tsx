"use client";
import { useState, useRef } from 'react';
import { Upload, FileText } from 'lucide-react';
import { motion } from 'framer-motion';

export default function Sidebar() {
  const [docs, setDocs] = useState<string[]>([]);
  const [isUploading, setIsUploading] = useState(false);
  const fileInputRef = useRef<HTMLInputElement>(null);

  const handleUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;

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
        setDocs([...docs, file.name]);
      } else {
        alert("Upload failed: " + data.detail);
      }
    } catch (err) {
      alert("Error connecting to backend API.");
    } finally {
      setIsUploading(false);
      if (fileInputRef.current) fileInputRef.current.value = "";
    }
  };

  return (
    <motion.div 
      initial={{ x: -100, opacity: 0 }}
      animate={{ x: 0, opacity: 1 }}
      transition={{ duration: 0.5, ease: "easeOut" }}
      className="w-72 bg-gray-900/30 backdrop-blur-xl border-r border-white/10 flex flex-col shadow-2xl relative z-10"
    >
      <div className="p-6 border-b border-white/10">
        <input 
          type="file" 
          accept=".pdf" 
          className="hidden" 
          ref={fileInputRef} 
          onChange={handleUpload} 
        />
        <motion.button 
          whileHover={{ scale: 1.02, boxShadow: "0 0 20px rgba(34,211,238,0.3)" }}
          whileTap={{ scale: 0.98 }}
          onClick={() => fileInputRef.current?.click()}
          disabled={isUploading}
          className="w-full bg-gradient-to-r from-cyan-600 to-indigo-600 hover:from-cyan-500 hover:to-indigo-500 text-white font-medium py-3 px-4 rounded-xl transition-all flex items-center justify-center gap-2 shadow-lg shadow-cyan-900/20 disabled:opacity-50 border border-white/10"
        >
          {isUploading ? (
             <span className="animate-pulse">Uploading...</span>
          ) : (
            <>
              <Upload className="h-5 w-5" />
              Upload Document
            </>
          )}
        </motion.button>
      </div>
      <div className="flex-1 overflow-y-auto p-6 scrollbar-thin scrollbar-thumb-white/10">
        <h2 className="text-xs uppercase tracking-widest text-cyan-500/70 font-bold mb-4">Documents</h2>
        {docs.length === 0 && <p className="text-xs text-cyan-200/40 italic">No documents uploaded.</p>}
        <ul className="space-y-3">
          {docs.map((doc, i) => (
            <motion.li 
              initial={{ opacity: 0, x: -10 }}
              animate={{ opacity: 1, x: 0 }}
              transition={{ delay: i * 0.1 }}
              key={i} 
              className="flex items-center gap-3 p-3 hover:bg-white/5 rounded-xl cursor-pointer transition-all border border-transparent hover:border-white/10 group"
            >
              <FileText className="h-5 w-5 text-cyan-500/50 group-hover:text-cyan-400 transition-colors" />
              <span className="text-sm text-cyan-100/80 truncate group-hover:text-white transition-colors">{doc}</span>
            </motion.li>
          ))}
        </ul>
      </div>
    </motion.div>
  );
}
