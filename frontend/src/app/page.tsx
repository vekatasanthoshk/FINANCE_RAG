import Sidebar from '@/components/Sidebar';
import ChatArea from '@/components/ChatArea';
import MetricsPanel from '@/components/MetricsPanel';
import Scene3D from '@/components/Scene3D';

export default function Home() {
  return (
    <div className="flex h-screen text-gray-100 overflow-hidden font-sans relative bg-gray-950">
      <Scene3D />
      <div className="flex flex-1 z-10 w-full h-full">
        <Sidebar />
        <div className="flex flex-col flex-1">
          <header className="h-16 border-b border-white/10 flex items-center px-6 justify-between bg-gray-900/40 backdrop-blur-xl">
            <h1 className="text-xl font-bold bg-gradient-to-r from-cyan-400 to-indigo-400 bg-clip-text text-transparent drop-shadow-sm">
              Financial RAG
            </h1>
            <div className="flex items-center gap-2">
              <div className="w-2 h-2 rounded-full bg-cyan-400 animate-pulse shadow-[0_0_8px_rgba(34,211,238,0.8)]"></div>
              <span className="text-sm text-cyan-100/70 font-medium tracking-wide">SYSTEM ONLINE</span>
            </div>
          </header>
          <div className="flex flex-1 overflow-hidden">
            <ChatArea />
            <MetricsPanel />
          </div>
        </div>
      </div>
    </div>
  );
}
