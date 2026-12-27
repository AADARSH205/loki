'use client';

import { LineChart, Line, BarChart, Bar, XAxis, YAxis, Tooltip, ResponsiveContainer } from 'recharts';
import { Users, MessageSquare, Mic, Volume2 } from 'lucide-react';

export default function DashboardPage() {
  const stats = {
    conversations: 42,
    messages: 156,
    spokenMinutes: 12.5,
    voiceShare: 78,
  };

  const voiceVsTextData = [
    { day: 'Mon', voice: 65, text: 35 },
    { day: 'Tue', voice: 70, text: 30 },
    { day: 'Wed', voice: 55, text: 45 },
    { day: 'Thu', voice: 80, text: 20 },
    { day: 'Fri', voice: 75, text: 25 },
    { day: 'Sat', voice: 60, text: 40 },
    { day: 'Sun', voice: 85, text: 15 },
  ];

  const recentConversations = [
    { id: 1, name: 'Research Notes', local_model: 'qwen3.5:9b', last_message: '2 min ago' },
    { id: 2, name: 'Project Planning', local_model: 'qwen3.5:9b', last_message: '1 hour ago' },
    { id: 3, name: 'Meeting Prep', local_model: 'qwen3.5:9b', last_message: '3 hours ago' },
  ];

  return (
    <div className="p-6 overflow-y-auto">
      <h1 className="text-2xl font-bold mb-6">Dashboard</h1>

      {/* KPI Cards */}
      <div className="grid grid-cols-4 gap-4 mb-6">
        <div className="bg-gray-900 border border-gray-800 rounded-xl p-4">
          <div className="flex items-center gap-2 mb-2">
            <Users size={18} className="text-blue-400" />
            <span className="text-sm text-gray-400">Conversations</span>
          </div>
          <div className="text-2xl font-bold text-white">{stats.conversations}</div>
        </div>

        <div className="bg-gray-900 border border-gray-800 rounded-xl p-4">
          <div className="flex items-center gap-2 mb-2">
            <MessageSquare size={18} className="text-green-400" />
            <span className="text-sm text-gray-400">Messages</span>
          </div>
          <div className="text-2xl font-bold text-white">{stats.messages}</div>
        </div>

        <div className="bg-gray-900 border border-gray-800 rounded-xl p-4">
          <div className="flex items-center gap-2 mb-2">
            <Mic size={18} className="text-purple-400" />
            <span className="text-sm text-gray-400">Spoken</span>
          </div>
          <div className="text-2xl font-bold text-white">{stats.spokenMinutes}m</div>
        </div>

        <div className="bg-gray-900 border border-gray-800 rounded-xl p-4">
          <div className="flex items-center gap-2 mb-2">
            <Volume2 size={18} className="text-pink-400" />
            <span className="text-sm text-gray-400">Voice Share</span>
          </div>
          <div className="text-2xl font-bold text-white">{stats.voiceShare}%</div>
        </div>
      </div>

      {/* Charts */}
      <div className="grid grid-cols-2 gap-6 mb-6">
        <div className="bg-gray-900 border border-gray-800 rounded-xl p-4">
          <div className="font-medium text-white mb-4">Voice vs. Text (14 days)</div>
          <ResponsiveContainer width="100%" height={200}>
            <LineChart data={voiceVsTextData}>
              <XAxis dataKey="day" tick={{ fill: '#9ca3af', fontSize: 12 }} />
              <YAxis hide />
              <Tooltip contentStyle={{ backgroundColor: '#1f2937', border: 'none' }} />
              <Line type="monotone" dataKey="voice" stroke="#8b5cf6" strokeWidth={2} dot={{ fill: '#8b5cf6' }} />
              <Line type="monotone" dataKey="text" stroke="#3b82f6" strokeWidth={2} dot={{ fill: '#3b82f6' }} />
            </LineChart>
          </ResponsiveContainer>
        </div>

        <div className="bg-gray-900 border border-gray-800 rounded-xl p-4">
          <div className="font-medium text-white mb-4">Active Brain</div>
          <div className="text-3xl font-bold text-white mb-2">qwen3.5:9b</div>
          <div className="flex items-center gap-2 text-sm text-green-400">
            <span className="w-2 h-2 rounded-full bg-green-400" />
            Local • Running
          </div>
          <div className="text-xs text-gray-500 mt-2">
            Model loaded in 45s • 85% KV-cache utilization
          </div>
        </div>
      </div>

      {/* Recent Conversations */}
      <div className="bg-gray-900 border border-gray-800 rounded-xl p-4">
        <div className="font-medium text-white mb-3">Recent Conversations</div>
        <div className="space-y-2">
          {recentConversations.map((conv) => (
            <div key={conv.id} className="flex items-center justify-between p-3 bg-gray-800 rounded-lg">
              <div>
                <div className="font-medium text-white text-sm">{conv.name}</div>
                <div className="text-xs text-gray-500">{conv.local_model}</div>
              </div>
              <div className="text-xs text-gray-400">{conv.last_message}</div>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}
