'use client';

import { useState } from 'react';
import { Activity, Globe, FileText, Database, MessageSquare, Zap } from 'lucide-react';

export default function NetworkPage() {
  const [showDrawer, setShowDrawer] = useState(false);
  const [isLive, setIsLive] = useState(true);

  const coreNodes = [
    { id: 'voice', label: 'Voice', icon: Zap, color: 'from-pink-500 to-rose-500' },
    { id: 'web', label: 'Web', icon: Globe, color: 'from-blue-500 to-cyan-500' },
    { id: 'files', label: 'Files', icon: FileText, color: 'from-green-500 to-emerald-500' },
    { id: 'memory', label: 'Memory', icon: Database, color: 'from-purple-500 to-violet-500' },
    { id: 'chat', label: 'Chat', icon: MessageSquare, color: 'from-orange-500 to-amber-500' },
  ];

  const appNodes = [
    { id: 'chat-api', label: 'Chat API', pulse: true },
    { id: 'voice-api', label: 'Voice API', pulse: true },
    { id: 'files-api', label: 'Files API', pulse: true },
    { id: 'vault-api', label: 'Vault API', pulse: true },
    { id: 'workflows-api', label: 'Workflows', pulse: true },
  ];

  return (
    <div className="h-full flex flex-col">
      {/* Header */}
      <div className="p-4 border-b border-gray-800 flex items-center justify-between">
        <h1 className="text-xl font-bold">Neural Network</h1>

        <div className="flex items-center gap-3">
          <button
            onClick={() => setShowDrawer(!showDrawer)}
            className="flex items-center gap-2 px-3 py-2 bg-gray-900 border border-gray-700 rounded-lg text-sm text-gray-400 hover:text-white hover:border-gray-600 transition-colors"
          >
            <Activity size={14} />
            Live Activity
          </button>

          <div className={`flex items-center gap-2 px-3 py-2 rounded-lg text-xs transition-colors ${isLive ? 'bg-green-500/20 text-green-400' : 'bg-gray-900 text-gray-500'}`}>
            <span className={`w-2 h-2 rounded-full ${isLive ? 'bg-green-400' : 'bg-gray-600'}`} />
            {isLive ? 'LIVE' : 'STANDBY'}
          </div>
        </div>
      </div>

      {/* 3D Orb Visualization */}
      <div className="flex-1 relative overflow-hidden">
        {/* Central Orb */}
        <div className="absolute inset-0 flex items-center justify-center">
          <div className="w-64 h-64 rounded-full bg-gradient-to-br from-blue-500 via-purple-500 to-pink-500 blur-3xl opacity-20 animate-orb-pulse" />
          <div className="relative z-10 w-48 h-48 rounded-full bg-gradient-to-br from-blue-500 via-purple-500 to-pink-500 flex items-center justify-center shadow-2xl">
            <div className="w-32 h-32 rounded-full bg-gradient-to-br from-blue-500 via-purple-500 to-pink-500 flex items-center justify-center">
              <span className="text-white font-bold text-4xl">L</span>
            </div>
          </div>
        </div>

        {/* Core Nodes */}
        {coreNodes.map((node, i) => (
          <div
            key={node.id}
            className="absolute"
            style={{
              top: `${20 + i * 20}%`,
              left: i % 2 === 0 ? '20%' : '78%',
            }}
          >
            <div className={`w-12 h-12 rounded-xl bg-gradient-to-br ${node.color} flex items-center justify-center shadow-lg`}>
              <node.icon className="text-white" size={20} />
            </div>
            <div className="absolute -top-8 left-1/2 -translate-x-1/2 text-xs text-gray-400 whitespace-nowrap">
              {node.label}
            </div>
          </div>
        ))}

        {/* App Nodes */}
        {appNodes.map((node, i) => (
          <div
            key={node.id}
            className="absolute"
            style={{
              top: `${30 + (i % 3) * 15}%`,
              left: `${35 + Math.floor(i / 3) * 25}%`,
            }}
          >
            <div className={`w-8 h-8 rounded-lg bg-gray-800 border-2 ${node.pulse ? 'border-green-500' : 'border-gray-700'} flex items-center justify-center`}>
              <Activity size={12} className={node.pulse ? 'text-green-400' : 'text-gray-500'} />
            </div>
          </div>
        ))}

        {/* Activity Drawer */}
        {showDrawer && (
          <div className="absolute right-0 top-16 bottom-4 w-72 bg-gray-900 border-l border-gray-800 overflow-y-auto">
            <div className="p-3 border-b border-gray-800 font-medium text-white text-sm">
              Recent Activity
            </div>
            <div className="p-3 space-y-2">
              <div className="p-2 bg-gray-800 rounded-lg text-xs text-gray-400">
                <span className="text-blue-400">Chat</span> • User asked about weather
              </div>
              <div className="p-2 bg-gray-800 rounded-lg text-xs text-gray-400">
                <span className="text-green-400">Files</span> • Extracted text from PDF
              </div>
              <div className="p-2 bg-gray-800 rounded-lg text-xs text-gray-400">
                <span className="text-purple-400">Web</span> • Loaded example.com
              </div>
            </div>
          </div>
        )}
      </div>

      {/* Bottom Talk Bar */}
      <div className="p-4 border-t border-gray-800">
        <div className="flex items-center gap-3">
          <input
            type="text"
            placeholder="Ask Loki..."
            className="flex-1 bg-gray-900 border border-gray-700 rounded-xl px-4 py-3 text-white placeholder-gray-500 focus:outline-none focus:border-blue-500"
          />
          <button className="p-3 rounded-xl bg-blue-600 hover:bg-blue-700 text-white transition-colors">
            <Zap size={18} />
          </button>
        </div>
      </div>
    </div>
  );
}
