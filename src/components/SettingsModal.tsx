'use client';

import { useState, useEffect } from 'react';

export default function SettingsModal() {
  const [isOpen, setIsOpen] = useState(false);
  const [settings, setSettings] = useState({
    name: 'Loki',
    instructions: '',
    active_brain: 'local',
    local_model: 'qwen3.5:9b',
    cloud_model: 'meta/llama-3.3-70b-instruct',
    voice_profile: '',
    orb_style: 'ring',
    approval_mode: 'ask_before_publish',
  });

  useEffect(() => {
    const saved = localStorage.getItem('loki_settings');
    if (saved) {
      setSettings(JSON.parse(saved));
    }
  }, []);

  const handleSave = () => {
    localStorage.setItem('loki_settings', JSON.stringify(settings));
    setIsOpen(false);
  };

  if (!isOpen) return null;

  return (
    <div className="fixed inset-0 bg-black/70 flex items-center justify-center z-50">
      <div className="bg-gray-900 rounded-xl p-6 w-full max-w-md max-h-[90vh] overflow-y-auto">
        <h2 className="text-xl font-bold mb-4">Settings</h2>

        <div className="space-y-4">
          <div>
            <label className="block text-sm text-gray-400 mb-1">Loki Name</label>
            <input
              type="text"
              value={settings.name}
              onChange={(e) => setSettings({ ...settings, name: e.target.value })}
              className="w-full bg-gray-800 border border-gray-700 rounded-lg px-3 py-2 text-white"
            />
          </div>

          <div>
            <label className="block text-sm text-gray-400 mb-1">Instructions</label>
            <textarea
              value={settings.instructions}
              onChange={(e) => setSettings({ ...settings, instructions: e.target.value })}
              className="w-full bg-gray-800 border border-gray-700 rounded-lg px-3 py-2 text-white min-h-[100px]"
            />
          </div>

          <div>
            <label className="block text-sm text-gray-400 mb-1">Active Brain</label>
            <select
              value={settings.active_brain}
              onChange={(e) => setSettings({ ...settings, active_brain: e.target.value })}
              className="w-full bg-gray-800 border border-gray-700 rounded-lg px-3 py-2 text-white"
            >
              <option value="local">Local (Ollama)</option>
              <option value="cloud">Cloud (NVIDIA NIM)</option>
            </select>
          </div>

          <div>
            <label className="block text-sm text-gray-400 mb-1">Local Model</label>
            <input
              type="text"
              value={settings.local_model}
              onChange={(e) => setSettings({ ...settings, local_model: e.target.value })}
              className="w-full bg-gray-800 border border-gray-700 rounded-lg px-3 py-2 text-white"
            />
          </div>

          <div>
            <label className="block text-sm text-gray-400 mb-1">Cloud Model</label>
            <input
              type="text"
              value={settings.cloud_model}
              onChange={(e) => setSettings({ ...settings, cloud_model: e.target.value })}
              className="w-full bg-gray-800 border border-gray-700 rounded-lg px-3 py-2 text-white"
            />
          </div>

          <div>
            <label className="block text-sm text-gray-400 mb-1">Voice Profile ID</label>
            <input
              type="text"
              value={settings.voice_profile}
              onChange={(e) => setSettings({ ...settings, voice_profile: e.target.value })}
              placeholder="Leave empty for default"
              className="w-full bg-gray-800 border border-gray-700 rounded-lg px-3 py-2 text-white"
            />
          </div>

          <div>
            <label className="block text-sm text-gray-400 mb-1">Orb Style</label>
            <select
              value={settings.orb_style}
              onChange={(e) => setSettings({ ...settings, orb_style: e.target.value })}
              className="w-full bg-gray-800 border border-gray-700 rounded-lg px-3 py-2 text-white"
            >
              <option value="ring">Ring</option>
              <option value="cube">Cube</option>
              <option value="face">Face</option>
            </select>
          </div>

          <div>
            <label className="block text-sm text-gray-400 mb-1">Approval Mode</label>
            <select
              value={settings.approval_mode}
              onChange={(e) => setSettings({ ...settings, approval_mode: e.target.value })}
              className="w-full bg-gray-800 border border-gray-700 rounded-lg px-3 py-2 text-white"
            >
              <option value="ask_before_publish">Ask Before Publish</option>
              <option value="ask_every_step">Ask Every Step</option>
              <option value="auto">Auto (End-to-End)</option>
            </select>
          </div>
        </div>

        <div className="flex gap-3 mt-6">
          <button
            onClick={handleSave}
            className="flex-1 bg-blue-600 hover:bg-blue-700 text-white py-2 rounded-lg"
          >
            Save & Close
          </button>
          <button
            onClick={() => setIsOpen(false)}
            className="flex-1 bg-gray-800 hover:bg-gray-700 text-white py-2 rounded-lg"
          >
            Cancel
          </button>
        </div>
      </div>
    </div>
  );
}
