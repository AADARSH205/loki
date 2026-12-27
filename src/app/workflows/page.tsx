'use client';

import { useState } from 'react';
import { Play, Clock, RefreshCw, Save } from 'lucide-react';

export default function WorkflowsPage() {
  const [activeTab, setActiveTab] = useState<'your-workflows' | 'templates' | 'schedules' | 'builder'>('your-workflows');

  return (
    <div className="h-full flex flex-col">
      {/* Tabs */}
      <div className="flex items-center gap-2 border-b border-gray-800 p-2">
        <button
          onClick={() => setActiveTab('your-workflows')}
          className={`px-4 py-2 rounded-lg text-sm transition-colors ${
            activeTab === 'your-workflows' ? 'bg-blue-600 text-white' : 'text-gray-400 hover:bg-gray-800'
          }`}
        >
          Your Workflows
        </button>
        <button
          onClick={() => setActiveTab('templates')}
          className={`px-4 py-2 rounded-lg text-sm transition-colors ${
            activeTab === 'templates' ? 'bg-blue-600 text-white' : 'text-gray-400 hover:bg-gray-800'
          }`}
        >
          Templates
        </button>
        <button
          onClick={() => setActiveTab('schedules')}
          className={`px-4 py-2 rounded-lg text-sm transition-colors ${
            activeTab === 'schedules' ? 'bg-blue-600 text-white' : 'text-gray-400 hover:bg-gray-800'
          }`}
        >
          Schedules
        </button>
        <button
          onClick={() => setActiveTab('builder')}
          className={`px-4 py-2 rounded-lg text-sm transition-colors ${
            activeTab === 'builder' ? 'bg-blue-600 text-white' : 'text-gray-400 hover:bg-gray-800'
          }`}
        >
          Visual Builder
        </button>
      </div>

      {/* Tab Content */}
      <div className="flex-1 overflow-y-auto p-6">
        {activeTab === 'your-workflows' && (
          <div className="space-y-4">
            <div className="flex items-center justify-between">
              <h2 className="text-lg font-semibold">Your Workflows</h2>
              <button className="flex items-center gap-2 px-4 py-2 bg-blue-600 hover:bg-blue-700 text-white rounded-lg text-sm transition-colors">
                <Play size={14} />
                Create New
              </button>
            </div>

            {/* Workflow Cards */}
            <div className="space-y-3">
              <div className="bg-gray-900 border border-gray-800 rounded-xl p-4">
                <div className="flex items-start justify-between mb-3">
                  <div>
                    <div className="font-medium text-white">Research & Write Article</div>
                    <div className="text-sm text-gray-500 mt-1">
                      <span className="text-blue-400">research</span> → <span className="text-green-400">copywriter</span>
                    </div>
                  </div>
                  <div className="flex items-center gap-2">
                    <span className="px-2 py-1 bg-green-500/20 text-green-400 rounded text-xs">Completed</span>
                  </div>
                </div>
                <div className="text-sm text-gray-400 mb-3">
                  Gathered facts from 5 sources and drafted a 500-word article about AI assistants.
                </div>
                <div className="flex items-center justify-between">
                  <div className="flex items-center gap-2 text-xs text-gray-500">
                    <Clock size={12} />
                    Started 2 hours ago
                  </div>
                  <div className="flex items-center gap-2">
                    <button className="p-2 hover:bg-gray-800 rounded-lg">
                      <RefreshCw size={14} />
                    </button>
                    <button className="p-2 bg-blue-600 hover:bg-blue-700 rounded-lg text-white">
                      Run
                    </button>
                  </div>
                </div>
              </div>
            </div>
          </div>
        )}

        {activeTab === 'templates' && (
          <div className="space-y-4">
            <h2 className="text-lg font-semibold">Templates</h2>
            <div className="grid grid-cols-2 gap-3">
              {['Social Media Post', 'News Digest', 'Email Draft', 'Meeting Prep', 'Website Teardown', 'YouTube Summary', 'One Idea', 'Weekly Vault'].map((name, i) => (
                <div key={i} className="p-4 bg-gray-900 border border-gray-800 rounded-xl hover:border-gray-700 cursor-pointer transition-colors">
                  <div className="font-medium text-white">{name}</div>
                  <div className="text-xs text-gray-500 mt-1">
                    {['Social Media', 'Research', 'Email & Productivity', 'Email & Productivity', 'Research', 'Research', 'Social Media', 'Content'][i]}
                  </div>
                </div>
              ))}
            </div>
          </div>
        )}

        {activeTab === 'schedules' && (
          <div className="space-y-4">
            <h2 className="text-lg font-semibold">Schedules</h2>
            <div className="p-4 bg-gray-900 border border-gray-800 rounded-xl">
              <div className="font-medium text-white mb-2">Weekly Vault Review</div>
              <div className="text-sm text-gray-400 mb-3">Summarize vault contents every Sunday at 9 AM</div>
              <div className="flex items-center justify-between">
                <button className="px-4 py-2 bg-gray-800 hover:bg-gray-700 rounded-lg text-sm text-gray-400">
                  Run Now
                </button>
                <button className="px-4 py-2 bg-blue-600 hover:bg-blue-700 rounded-lg text-sm text-white">
                  Enable
                </button>
              </div>
            </div>
          </div>
        )}

        {activeTab === 'builder' && (
          <div className="h-full flex">
            {/* Left Panel - Agents */}
            <div className="w-48 border-r border-gray-800 p-3 space-y-2">
              {['Research', 'Copywriter', 'Image', 'Publisher', 'Assistant'].map((agent, i) => (
                <div
                  key={i}
                  className="p-3 bg-gray-900 border border-gray-800 rounded-lg cursor-move hover:border-blue-500 transition-colors"
                >
                  <div className="font-medium text-white text-sm">{agent}</div>
                </div>
              ))}
            </div>

            {/* Center Panel - Steps */}
            <div className="flex-1 p-4 space-y-3">
              <div className="text-sm text-gray-500">Drag agents into the workflow chain:</div>
              <div className="p-4 bg-gray-900 border border-gray-800 rounded-xl">
                <div className="font-medium text-white text-sm">Start</div>
              </div>
              <div className="p-4 bg-gray-900 border-2 border-dashed border-gray-700 rounded-xl hover:border-blue-500 transition-colors">
                <div className="font-medium text-white text-sm">+ Add Step</div>
              </div>
            </div>

            {/* Right Panel - Inspector */}
            <div className="w-64 border-l border-gray-800 p-3">
              <div className="font-medium text-white mb-3">Workflow Settings</div>
              <div className="space-y-3">
                <div>
                  <div className="text-xs text-gray-500 mb-1">Name</div>
                  <input type="text" defaultValue="Research & Write" className="w-full bg-gray-900 border border-gray-700 rounded-lg px-3 py-2 text-sm text-white" />
                </div>
                <div>
                  <div className="text-xs text-gray-500 mb-1">Approval Mode</div>
                  <select className="w-full bg-gray-900 border border-gray-700 rounded-lg px-3 py-2 text-sm text-white">
                    <option>Ask Before Publish</option>
                    <option>Ask Every Step</option>
                    <option>Auto</option>
                  </select>
                </div>
              </div>
              <div className="flex gap-2 mt-4">
                <button className="flex-1 py-2 bg-gray-800 hover:bg-gray-700 rounded-lg text-sm text-gray-400">
                  Save as Template
                </button>
                <button className="flex-1 py-2 bg-blue-600 hover:bg-blue-700 rounded-lg text-sm text-white">
                  Create & Run
                </button>
              </div>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
