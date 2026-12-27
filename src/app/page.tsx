'use client';

import { useState, useEffect } from 'react';
import { MessageSquare, Mic, Settings } from 'lucide-react';
import SettingsModal from '@/components/SettingsModal';

export default function HomePage() {
  const [messages, setMessages] = useState<{ role: 'user' | 'assistant'; content: string }[]>([]);
  const [input, setInput] = useState('');
  const [isSpeaking, setIsSpeaking] = useState(false);

  // Load messages from localStorage
  useEffect(() => {
    const saved = localStorage.getItem('loki_messages');
    if (saved) {
      setMessages(JSON.parse(saved));
    }
  }, []);

  const handleSend = async () => {
    if (!input.trim()) return;

    const userMessage = { role: 'user' as const, content: input };
    setMessages((prev) => [...prev, userMessage]);
    setInput('');

    try {
      const response = await fetch('/api/chat', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ messages: [...messages, userMessage] }),
      });

      const data = await response.json();
      const assistantMessage = { role: 'assistant' as const, content: data.messages[data.messages.length - 1].content };
      setMessages((prev) => [...prev, assistantMessage]);
      localStorage.setItem('loki_messages', JSON.stringify(data.messages));
    } catch (error) {
      console.error('Chat error:', error);
      setMessages((prev) => [
        ...prev,
        { role: 'assistant' as const, content: "I'm having trouble connecting. Please check your connection and try again." },
      ]);
    }
  };

  const handleKeyPress = (e: React.KeyboardEvent) => {
    if (e.key === 'Enter') {
      handleSend();
    }
  };

  return (
    <div className="h-full flex flex-col items-center justify-center relative">
      <SettingsModal />

      {/* 3D Orb Background */}
      <div className="absolute inset-0 flex items-center justify-center">
        <div className="w-64 h-64 rounded-full bg-gradient-to-br from-blue-500 via-purple-500 to-pink-500 opacity-20 blur-3xl animate-pulse" />
      </div>

      {/* Welcome Text */}
      <h1 className="text-3xl font-bold bg-gradient-to-r from-blue-400 via-purple-400 to-pink-400 bg-clip-text text-transparent mb-4">
        Loki
      </h1>
      <p className="text-gray-400 mb-8">Your local AI assistant</p>

      {/* Chat Interface */}
      <div className="w-full max-w-2xl h-[60vh] bg-gray-900/50 backdrop-blur-sm rounded-xl border border-gray-800 p-4 overflow-y-auto">
        {messages.length === 0 ? (
          <div className="text-center text-gray-500">
            <MessageSquare size={48} className="mx-auto mb-4 opacity-50" />
            <p>Start a conversation with Loki</p>
            <p className="text-sm mt-2">Try: "Help me organize my notes"</p>
          </div>
        ) : (
          messages.map((msg, index) => (
            <div
              key={index}
              className={`mb-4 ${msg.role === 'user' ? 'text-right' : 'text-left'}`}
            >
              <div
                className={`inline-block max-w-[80%] p-3 rounded-xl ${
                  msg.role === 'user'
                    ? 'bg-blue-600/20 text-blue-400'
                    : 'bg-gray-800 text-gray-200'
                }`}
              >
                {msg.content}
              </div>
            </div>
          ))
        )}
      </div>

      {/* Input Bar */}
      <div className="w-full max-w-2xl mt-4 flex gap-3">
        <input
          type="text"
          value={input}
          onChange={(e) => setInput(e.target.value)}
          onKeyPress={handleKeyPress}
          placeholder="Type your message..."
          className="flex-1 bg-gray-900 border border-gray-700 rounded-xl px-4 py-3 text-white placeholder-gray-500 focus:outline-none focus:border-blue-500"
        />
        <button
          onClick={handleSend}
          disabled={!input.trim()}
          className="p-3 bg-blue-600 hover:bg-blue-700 disabled:bg-gray-800 disabled:text-gray-500 rounded-xl transition-colors"
        >
          <MessageSquare size={20} />
        </button>
      </div>

      {/* Voice Toggle */}
      <div className="mt-4 flex items-center gap-4">
        <button
          onClick={() => setIsSpeaking(!isSpeaking)}
          className={`flex items-center gap-2 px-4 py-2 rounded-lg transition-colors ${
            isSpeaking ? 'bg-green-600' : 'bg-gray-900 hover:bg-gray-800'
          }`}
        >
          <Mic size={16} />
          <span className="text-sm">{isSpeaking ? 'Stop Voice' : 'Enable Voice'}</span>
        </button>
      </div>
    </div>
  );
}
