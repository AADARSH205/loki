'use client';

import { useState, useEffect } from 'react';

export default function ActivityDrawer() {
  const [events, setEvents] = useState<any[]>([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    const fetchEvents = async () => {
      try {
        const res = await fetch('/activity');
        const data = await res.json();
        setEvents(data);
      } catch (error) {
        console.error('Activity fetch error:', error);
      } finally {
        setLoading(false);
      }
    };

    fetchEvents();
    const interval = setInterval(fetchEvents, 2000);
    return () => clearInterval(interval);
  }, []);

  return (
    <div className="absolute right-0 top-16 w-80 bg-gray-900 border-l border-gray-800 p-4">
      <div className="flex items-center justify-between mb-4">
        <h3 className="font-semibold">Live Activity</h3>
        <span className="text-xs text-green-400 flex items-center gap-1">
          <span className="w-2 h-2 bg-green-400 rounded-full animate-pulse" />
          Live
        </span>
      </div>

      <div className="space-y-2">
        {loading ? (
          <div className="text-sm text-gray-500">Loading...</div>
        ) : events.length === 0 ? (
          <div className="text-sm text-gray-500">No recent activity</div>
        ) : (
          events.slice(0, 10).map((event) => (
            <div key={event.id} className="text-xs p-2 bg-gray-800 rounded-lg">
              <div className="text-gray-400 truncate">{event.name}</div>
              <div className="text-gray-300 truncate">{event.result?.substring(0, 60)}</div>
              <div className="text-gray-500 text-[10px] mt-1">
                {new Date(event.started_at).toLocaleTimeString()}
              </div>
            </div>
          ))
        )}
      </div>
    </div>
  );
}
