'use client';

import { useState } from 'react';
import { Save, Moon, Sun, Monitor, Circle, Box, Smile } from 'lucide-react';

export default function SettingsPage() {
  const [settings, setSettings] = useState({
    name: 'Loki',
    instructions: 'You are a helpful local AI assistant.',
    activeBrain: 'local',
    localModel: 'qwen3.5:9b',
    cloudModel: 'meta/llama-3.3-70b-instruct',
    voiceStudioProfileId: '',
    orbStyle: 'ring' as 'ring' | 'cube' | 'face',
    approvalMode: 'ask_before_publish' as 'ask_before_publish' | 'ask_every_step' | 'auto',
  });

  return (
    <div className="p-6 max-w-2xl">
      <h1 className="text-2xl font-bold mb-6">Assistant Settings</h1>

      <div className="space-y-6">
        {/* Identity */}
        <div className="bg-gray-900 border border-gray-800 rounded-xl p-4">
          <h2 className="font-medium text-white mb-4">Identity</h2>
          <div className="space-y-4">
            <div>
              <label className="block text-sm text-gray-400 mb-1">Name</label>
              <input
                type="text"
                value={settings.name}
                onChange={(e) => setSettings({ ...settings, name: e.target.value })}
                className="w-full bg-gray-800 border border-gray-700 rounded-lg px-4 py-2 text-white focus:outline-none focus:border-blue-500"
              />
            </div>
            <div>
              <label className="block text-sm text-gray-400 mb-1">Instructions</label>
              <textarea
                value={settings.instructions}
                onChange={(e) => setSettings({ ...settings, instructions: e.target.value })}
                rows={3}
                className="w-full bg-gray-800 border border-gray-700 rounded-lg px-4 py-2 text-white focus:outline-none focus:border-blue-500 resize-none"
              />
            </div>
          </div>
        </div>

        {/* Brain */}
        <div className="bg-gray-900 border border-gray-800 rounded-xl p-4">
          <h2 className="font-medium text-white mb-4">Brain</h2>
          <div className="space-y-4">
            <div>
              <label className="block text-sm text-gray-400 mb-1">Active Model</label>
              <select
                value={settings.activeBrain}
                onChange={(e) => setSettings({ ...settings, activeBrain: e.target.value })}
                className="w-full bg-gray-800 border border-gray-700 rounded-lg px-4 py-2 text-white focus:outline-none focus:border-blue-500"
              >
                <option value="local">Local (Ollama)</option>
                <option value="cloud">Cloud (NVIDIA NIM)</option>
              </select>
            </div>
            <div>
              <label className="block text-sm text-gray-400 mb-1">Local Model</label>
              <input
                type="text"
                value={settings.localModel}
                onChange={(e) => setSettings({ ...settings, localModel: e.target.value })}
                className="w-full bg-gray-800 border border-gray-700 rounded-lg px-4 py-2 text-white focus:outline-none focus:border-blue-500"
              />
            </div>
            <div>
              <label className="block text-sm text-gray-400 mb-1">Cloud Model</label>
              <input
                type="text"
                value={settings.cloudModel}
                onChange={(e) => setSettings({ ...settings, cloudModel: e.target.value })}
                className="w-full bg-gray-800 border border-gray-700 rounded-lg px-4 py-2 text-white focus:outline-none focus:border-blue-500"
              />
            </div>
          </div>
        </div>

        {/* Voice */}
        <div className="bg-gray-900 border border-gray-800 rounded-xl p-4">
          <h2 className="font-medium text-white mb-4">Voice</h2>
          <div className="space-y-4">
            <div>
              <label className="block text-sm text-gray-400 mb-1">VoiceStudio Profile ID</label>
              <input
                type="text"
                value={settings.voiceStudioProfileId}
                onChange={(e) => setSettings({ ...settings, voiceStudioProfileId: e.target.value })}
                placeholder="e.g., charles"
                className="w-full bg-gray-800 border border-gray-700 rounded-lg px-4 py-2 text-white focus:outline-none focus:border-blue-500"
              />
            </div>
          </div>
        </div>

        {/* Appearance */}
        <div className="bg-gray-900 border border-gray-800 rounded-xl p-4">
          <h2 className="font-medium text-white mb-4">Appearance</h2>
          <div className="space-y-4">
            <div>
              <label className="block text-sm text-gray-400 mb-2">Orb Style</label>
              <div className="flex gap-2">
                <button
                  onClick={() => setSettings({ ...settings, orbStyle: 'ring' })}
                  className={`flex-1 py-2 rounded-lg border-2 transition-colors ${
                    settings.orbStyle === 'ring'
                      ? 'border-blue-500 bg-blue-500/10 text-blue-400'
                      : 'border-gray-700 bg-gray-800 text-gray-400'
                  }`}
                >
                  <Circle size={16} className="mb-1" />
                  Circle
                </button>
                <button
                  onClick={() => setSettings({ ...settings, orbStyle: 'cube' })}
                  className={`flex-1 py-2 rounded-lg border-2 transition-colors ${
                    settings.orbStyle === 'cube'
                      ? 'border-blue-500 bg-blue-500/10 text-blue-400'
                      : 'border-gray-700 bg-gray-800 text-gray-400'
                  }`}
                >
                  <Box size={16} className="mb-1" />
                  Box
                </button>
                <button
                  onClick={() => setSettings({ ...settings, orbStyle: 'face' })}
                  className={`flex-1 py-2 rounded-lg border-2 transition-colors ${
                    settings.orbStyle === 'face'
                      ? 'border-blue-500 bg-blue-500/10 text-blue-400'
                      : 'border-gray-700 bg-gray-800 text-gray-400'
                  }`}
                >
                  <Smile size={16} className="mb-1" />
                  Smile
                </button>
              </div>
            </div>
          </div>
        </div>

        {/* Approval Mode */}
        <div className="bg-gray-900 border border-gray-800 rounded-xl p-4">
          <h2 className="font-medium text-white mb-4">Approval Mode</h2>
          <div className="space-y-2">
            {['ask_before_publish', 'ask_every_step', 'auto'].map((mode) => (
              <label key={mode} className="flex items-center gap-3 p-3 bg-gray-800 rounded-lg cursor-pointer hover:bg-gray-700">
                <input
                  type="radio"
                  name="approvalMode"
                  value={mode}
                  checked={settings.approvalMode === mode}
                  onChange={(e) => setSettings({ ...settings, approvalMode: e.target.value as 'ask_before_publish' | 'ask_every_step' | 'auto' })}
                  className="w-4 h-4 text-blue-600"
                />
                <span className="text-white capitalize">{mode.replace('_', ' ')}</span>
              </label>
            ))}
          </div>
        </div>

        {/* Save Button */}
        <button className="w-full py-3 bg-blue-600 hover:bg-blue-700 text-white rounded-xl font-medium transition-colors flex items-center justify-center gap-2">
          <Save size={18} />
          Save Settings
        </button>
      </div>
    </div>
  );
}
