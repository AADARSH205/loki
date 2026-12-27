'use client';

export default function AppsPage() {
  return (
    <div className="h-full flex">
      {/* Main Content */}
      <div className="flex-1 p-6 overflow-y-auto">
        <h1 className="text-2xl font-bold mb-6">Apps</h1>

        <div className="space-y-6">
          {/* App Cards */}
          <div className="grid grid-cols-2 gap-4">
            <div className="bg-gray-900 border border-gray-800 rounded-xl p-4">
              <div className="font-medium text-white mb-2">Gmail</div>
              <div className="text-sm text-gray-400">Connected</div>
              <div className="text-xs text-gray-500 mt-2">12 unread messages</div>
            </div>

            <div className="bg-gray-900 border border-gray-800 rounded-xl p-4">
              <div className="font-medium text-white mb-2">Google Calendar</div>
              <div className="text-sm text-gray-400">Connected</div>
              <div className="text-xs text-gray-500 mt-2">3 events today</div>
            </div>

            <div className="bg-gray-900 border border-gray-800 rounded-xl p-4">
              <div className="font-medium text-white mb-2">Google Drive</div>
              <div className="text-sm text-gray-400">Connected</div>
              <div className="text-xs text-gray-500 mt-2">2.4 GB used</div>
            </div>

            <div className="bg-gray-900 border border-gray-800 rounded-xl p-4">
              <div className="font-medium text-white mb-2">Notion</div>
              <div className="text-sm text-gray-400">Disconnected</div>
              <button className="text-xs text-blue-400 mt-2">Connect</button>
            </div>
          </div>
        </div>
      </div>

      {/* Right Panel - Scoped Chat */}
      <div className="w-80 bg-gray-950 border-l border-gray-800 p-4">
        <h3 className="font-semibold mb-4">Ask Loki about Gmail</h3>
        <div className="space-y-3">
          <div className="p-3 bg-gray-900 rounded-lg text-sm text-gray-400">
            I see you have 12 unread messages. Would you like me to summarize them?
          </div>
          <div className="p-3 bg-gray-900 rounded-lg text-sm text-gray-400">
            Your inbox is from @patil.pandurang@gmail.com
          </div>
        </div>
      </div>
    </div>
  );
}
