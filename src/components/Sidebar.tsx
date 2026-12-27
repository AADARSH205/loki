'use client';

import { useState } from 'react';
import {
  MessageSquare, Network, LayoutDashboard, Mic, Workflow,
  FolderOpen, Globe, Settings, History, Plus, Moon, Sun, Monitor
} from 'lucide-react';
import Link from 'next/link';
import { usePathname } from 'next/navigation';

export function Sidebar() {
  const pathname = usePathname();
  const [collapsed, setCollapsed] = useState(false);

  const navItems = [
    { path: '/', label: 'New Conversation', icon: Plus },
    { path: '/network', label: 'Network', icon: Network },
    { path: '/dashboard', label: 'Dashboard', icon: LayoutDashboard },
    { path: '/chat', label: 'Talk', icon: Mic },
    { path: '/workflows', label: 'Workflows', icon: Workflow },
    { path: '/files', label: 'Files', icon: FolderOpen },
    { path: '/connections', label: 'Connections', icon: Globe },
    { path: '/settings', label: 'Assistant', icon: Settings },
  ];

  const themeItems = [
    { path: '/', label: 'Light', icon: Sun, value: 'light' },
    { path: '/', label: 'System', icon: Monitor, value: 'system' },
    { path: '/', label: 'Dark', icon: Moon, value: 'dark' },
  ];

  return (
    <div className="w-64 bg-gray-900 border-r border-gray-800 flex flex-col">
      {/* Logo */}
      <div className="p-4 border-b border-gray-800">
        <div className="flex items-center gap-3">
          <div className="w-10 h-10 rounded-xl bg-gradient-to-br from-blue-500 via-purple-500 to-pink-500 flex items-center justify-center">
            <span className="text-white font-bold text-xl">L</span>
          </div>
          <span className="font-bold text-xl">Loki</span>
        </div>
      </div>

      {/* Navigation */}
      <nav className="flex-1 p-3 overflow-y-auto">
        <div className="space-y-1">
          {navItems.map((item) => (
            <Link
              key={item.path}
              href={item.path}
              className={`flex items-center gap-3 px-3 py-2 rounded-lg text-sm transition-colors ${
                pathname === item.path
                  ? 'bg-blue-600/20 text-blue-400'
                  : 'text-gray-400 hover:bg-gray-800 hover:text-gray-200'
              }`}
            >
              <item.icon size={18} />
              <span>{item.label}</span>
            </Link>
          ))}
        </div>
      </nav>

      {/* Theme Toggle */}
      <div className="p-3 border-t border-gray-800">
        <div className="space-y-1">
          {themeItems.map((item) => (
            <Link
              key={item.path}
              href={item.path}
              className={`flex items-center gap-3 px-3 py-2 rounded-lg text-sm transition-colors ${
                pathname === item.path
                  ? 'bg-purple-600/20 text-purple-400'
                  : 'text-gray-400 hover:bg-gray-800 hover:text-gray-200'
              }`}
            >
              <item.icon size={18} />
              <span>{item.label}</span>
            </Link>
          ))}
        </div>
      </div>
    </div>
  );
}
