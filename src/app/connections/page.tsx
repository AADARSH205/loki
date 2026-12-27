'use client';

import { useState } from 'react';
import { Globe, Mail, Calendar, HardDrive, FileText, Video, Camera, Briefcase, Share2 } from 'lucide-react';

export default function ConnectionsPage() {
  const [webBrowsing, setWebBrowsing] = useState(true);
  const [connectedApps, setConnectedApps] = useState(true);
  const [askBeforeChanges, setAskBeforeChanges] = useState(true);

  return (
    <div className="h-full flex flex-col">
      {/* Master Toggles */}
      <div className="p-4 border-b border-gray-800 space-y-3">
        <button
          onClick={() => setWebBrowsing(!webBrowsing)}
          className={`w-full flex items-center justify-between p-3 rounded-lg border transition-colors ${
            webBrowsing ? 'bg-green-500/10 border-green-500/50' : 'bg-gray-900 border-gray-700'
          }`}
        >
          <span className="text-white font-medium">Web Browsing</span>
          <div className={`w-10 h-6 rounded-full border-2 flex items-center px-1 ${
            webBrowsing ? 'bg-green-500 border-green-500' : 'bg-gray-700 border-gray-700'
          }`}>
            <div className={`w-4 h-4 rounded-full bg-white ${webBrowsing ? 'translate-x-4' : ''}`} />
          </div>
        </button>

        <button
          onClick={() => setConnectedApps(!connectedApps)}
          className={`w-full flex items-center justify-between p-3 rounded-lg border transition-colors ${
            connectedApps ? 'bg-green-500/10 border-green-500/50' : 'bg-gray-900 border-gray-700'
          }`}
        >
          <span className="text-white font-medium">Connected Apps</span>
          <div className={`w-10 h-6 rounded-full border-2 flex items-center px-1 ${
            connectedApps ? 'bg-green-500 border-green-500' : 'bg-gray-700 border-gray-700'
          }`}>
            <div className={`w-4 h-4 rounded-full bg-white ${connectedApps ? 'translate-x-4' : ''}`} />
          </div>
        </button>

        <button
          onClick={() => setAskBeforeChanges(!askBeforeChanges)}
          className={`w-full flex items-center justify-between p-3 rounded-lg border transition-colors ${
            askBeforeChanges ? 'bg-green-500/10 border-green-500/50' : 'bg-gray-900 border-gray-700'
          }`}
        >
          <span className="text-white font-medium">Ask Before Making Changes</span>
          <div className={`w-10 h-6 rounded-full border-2 flex items-center px-1 ${
            askBeforeChanges ? 'bg-green-500 border-green-500' : 'bg-gray-700 border-gray-700'
          }`}>
            <div className={`w-4 h-4 rounded-full bg-white ${askBeforeChanges ? 'translate-x-4' : ''}`} />
          </div>
        </button>
      </div>

      {/* App Cards */}
      <div className="flex-1 overflow-y-auto p-4 grid grid-cols-2 gap-3">
        {/* Gmail */}
        <div className="bg-gray-900 border border-gray-800 rounded-xl p-4">
          <div className="flex items-center gap-2 mb-3">
            <Mail className="text-red-400" size={20} />
            <span className="font-medium text-white">Gmail</span>
          </div>
          <div className="flex items-center justify-between">
            <span className="text-xs text-gray-500">Not connected</span>
            <button className="p-2 bg-blue-600 hover:bg-blue-700 rounded-lg text-white">
              Connect
            </button>
          </div>
        </div>

        {/* Google Calendar */}
        <div className="bg-gray-900 border border-gray-800 rounded-xl p-4">
          <div className="flex items-center gap-2 mb-3">
            <Calendar className="text-red-400" size={20} />
            <span className="font-medium text-white">Google Calendar</span>
          </div>
          <div className="flex items-center justify-between">
            <span className="text-xs text-gray-500">Not connected</span>
            <button className="p-2 bg-blue-600 hover:bg-blue-700 rounded-lg text-white">
              Connect
            </button>
          </div>
        </div>

        {/* Google Drive */}
        <div className="bg-gray-900 border border-gray-800 rounded-xl p-4">
          <div className="flex items-center gap-2 mb-3">
            <HardDrive className="text-blue-400" size={20} />
            <span className="font-medium text-white">Google Drive</span>
          </div>
          <div className="flex items-center justify-between">
            <span className="text-xs text-gray-500">Not connected</span>
            <button className="p-2 bg-blue-600 hover:bg-blue-700 rounded-lg text-white">
              Connect
            </button>
          </div>
        </div>

        {/* Google Docs */}
        <div className="bg-gray-900 border border-gray-800 rounded-xl p-4">
          <div className="flex items-center gap-2 mb-3">
            <FileText className="text-blue-400" size={20} />
            <span className="font-medium text-white">Google Docs</span>
          </div>
          <div className="flex items-center justify-between">
            <span className="text-xs text-gray-500">Not connected</span>
            <button className="p-2 bg-blue-600 hover:bg-blue-700 rounded-lg text-white">
              Connect
            </button>
          </div>
        </div>

        {/* Google Sheets */}
        <div className="bg-gray-900 border border-gray-800 rounded-xl p-4">
          <div className="flex items-center gap-2 mb-3">
            <FileText className="text-green-400" size={20} />
            <span className="font-medium text-white">Google Sheets</span>
          </div>
          <div className="flex items-center justify-between">
            <span className="text-xs text-gray-500">Not connected</span>
            <button className="p-2 bg-blue-600 hover:bg-blue-700 rounded-lg text-white">
              Connect
            </button>
          </div>
        </div>

        {/* Notion */}
        <div className="bg-gray-900 border border-gray-800 rounded-xl p-4">
          <div className="flex items-center gap-2 mb-3">
            <Globe className="text-white" size={20} />
            <span className="font-medium text-white">Notion</span>
          </div>
          <div className="flex items-center justify-between">
            <span className="text-xs text-gray-500">Not connected</span>
            <button className="p-2 bg-blue-600 hover:bg-blue-700 rounded-lg text-white">
              Connect
            </button>
          </div>
        </div>

        {/* YouTube */}
        <div className="bg-gray-900 border border-gray-800 rounded-xl p-4">
          <div className="flex items-center gap-2 mb-3">
            <Video className="text-red-500" size={20} />
            <span className="font-medium text-white">YouTube</span>
          </div>
          <div className="flex items-center justify-between">
            <span className="text-xs text-gray-500">Not connected</span>
            <button className="p-2 bg-blue-600 hover:bg-blue-700 rounded-lg text-white">
              Connect
            </button>
          </div>
        </div>

        {/* Camera */}
        <div className="bg-gray-900 border border-gray-800 rounded-xl p-4">
          <div className="flex items-center gap-2 mb-3">
            <Camera className="text-pink-500" size={20} />
            <span className="font-medium text-white">Camera</span>
          </div>
          <div className="flex items-center justify-between">
            <span className="text-xs text-gray-500">Not connected</span>
            <button className="p-2 bg-blue-600 hover:bg-blue-700 rounded-lg text-white">
              Connect
            </button>
          </div>
        </div>

        {/* LinkedIn */}
        <div className="bg-gray-900 border border-gray-800 rounded-xl p-4">
          <div className="flex items-center gap-2 mb-3">
            <Briefcase className="text-blue-600" size={20} />
            <span className="font-medium text-white">LinkedIn</span>
          </div>
          <div className="flex items-center justify-between">
            <span className="text-xs text-gray-500">Not connected</span>
            <button className="p-2 bg-blue-600 hover:bg-blue-700 rounded-lg text-white">
              Connect
            </button>
          </div>
        </div>

        {/* X/Share2 */}
        <div className="bg-gray-900 border border-gray-800 rounded-xl p-4">
          <div className="flex items-center gap-2 mb-3">
            <Share2 className="text-sky-400" size={20} />
            <span className="font-medium text-white">X/Share2</span>
          </div>
          <div className="flex items-center justify-between">
            <span className="text-xs text-gray-500">Not connected</span>
            <button className="p-2 bg-blue-600 hover:bg-blue-700 rounded-lg text-white">
              Connect
            </button>
          </div>
        </div>
      </div>

      {/* Snapshot Summary */}
      <div className="p-4 border-t border-gray-800">
        <div className="flex items-center justify-between">
          <span className="text-sm text-gray-400">Snapshot Summary</span>
          <button className="text-sm text-blue-400 hover:text-blue-300">Refresh</button>
        </div>
      </div>
    </div>
  );
}
