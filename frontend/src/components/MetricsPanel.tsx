"use client";
import { useState, useEffect } from 'react';
import { motion } from 'framer-motion';
import { Activity } from 'lucide-react';

export default function MetricsPanel() {
  const [metrics, setMetrics] = useState({
    total_queries: 0,
    blocked_queries: 0,
    pii_redactions: 0,
    avg_latency_ms: 0
  });

  useEffect(() => {
    const fetchMetrics = async () => {
      try {
        const res = await fetch("http://localhost:8000/metrics");
        if (res.ok) {
          const data = await res.json();
          setMetrics(data);
        }
      } catch (e) {
        console.error("Failed to fetch metrics");
      }
    };

    // Poll every 3 seconds
    const interval = setInterval(fetchMetrics, 3000);
    fetchMetrics(); // initial fetch

    return () => clearInterval(interval);
  }, []);

  const cardVariants = {
    hidden: { opacity: 0, y: 20 },
    visible: (i: number) => ({
      opacity: 1,
      y: 0,
      transition: { delay: i * 0.1, duration: 0.4 }
    })
  };

  return (
    <motion.div 
      initial={{ x: 100, opacity: 0 }}
      animate={{ x: 0, opacity: 1 }}
      transition={{ duration: 0.5, ease: "easeOut" }}
      className="w-80 bg-gray-900/30 backdrop-blur-xl border-l border-white/10 p-6 overflow-y-auto relative z-10 shadow-2xl"
    >
      <h2 className="text-sm uppercase tracking-widest font-bold text-cyan-400 mb-6 flex items-center justify-between">
        <div className="flex items-center gap-2">
          <Activity className="w-4 h-4" />
          Ops Dashboard
        </div>
        <div className="w-2 h-2 rounded-full bg-cyan-400 animate-pulse shadow-[0_0_8px_rgba(34,211,238,0.8)]" title="Live connection"></div>
      </h2>
      
      <div className="space-y-4">
        {/* Metric Card */}
        <motion.div custom={1} initial="hidden" animate="visible" variants={cardVariants} className="bg-white/5 p-5 rounded-2xl border border-white/10 hover:bg-white/10 transition-colors backdrop-blur-md">
          <h3 className="text-xs uppercase tracking-wider text-cyan-200/60 mb-1">Total Queries</h3>
          <div className="text-3xl font-bold text-white drop-shadow-[0_0_10px_rgba(255,255,255,0.3)]">{metrics.total_queries}</div>
        </motion.div>

        {/* Metric Card */}
        <motion.div custom={2} initial="hidden" animate="visible" variants={cardVariants} className="bg-white/5 p-5 rounded-2xl border border-white/10 hover:bg-white/10 transition-colors backdrop-blur-md">
          <h3 className="text-xs uppercase tracking-wider text-cyan-200/60 mb-1">Avg Latency</h3>
          <div className="text-3xl font-bold text-white drop-shadow-[0_0_10px_rgba(255,255,255,0.3)]">{metrics.avg_latency_ms}<span className="text-lg text-cyan-500/50 ml-1">ms</span></div>
        </motion.div>

        {/* Metric Card */}
        <motion.div custom={3} initial="hidden" animate="visible" variants={cardVariants} className="bg-red-900/10 p-5 rounded-2xl border border-red-500/20 hover:bg-red-900/20 transition-colors backdrop-blur-md">
          <h3 className="text-xs uppercase tracking-wider text-red-300/60 mb-1">Blocked Queries</h3>
          <div className="text-3xl font-bold text-red-400 drop-shadow-[0_0_10px_rgba(248,113,113,0.3)]">{metrics.blocked_queries}</div>
          <div className="text-xs text-red-400/50 mt-2 flex items-center gap-1">
            <span className="w-1.5 h-1.5 rounded-full bg-red-500"></span> Threat score &gt; 0.8
          </div>
        </motion.div>

        {/* Metric Card */}
        <motion.div custom={4} initial="hidden" animate="visible" variants={cardVariants} className="bg-indigo-900/10 p-5 rounded-2xl border border-indigo-500/20 hover:bg-indigo-900/20 transition-colors backdrop-blur-md">
          <h3 className="text-xs uppercase tracking-wider text-indigo-300/60 mb-1">PII Redactions</h3>
          <div className="text-3xl font-bold text-indigo-400 drop-shadow-[0_0_10px_rgba(129,140,248,0.3)]">{metrics.pii_redactions}</div>
        </motion.div>
      </div>
    </motion.div>
  );
}
