'use client';

import { useState, useRef, useEffect } from 'react';
import { Send, Mic, Moon, Sun, Monitor, User, Bot, Volume2, VolumeX, Settings } from 'lucide-react';

export default function ChatPage() {
  const [messages, setMessages] = useState([
    {
      id: 1,
      role: 'assistant',
      content: 'Hello! I\'m Loki. How can I help you today?',
    },
  ]);
  const [input, setInput] = useState('');
  const [isRecording, setIsRecording] = useState(false);
  const [isStandby, setIsStandby] = useState(true);
  const [voiceMode, setVoiceMode] = useState<'voice' | 'text'>('text');
  const [activeBrain, setActiveBrain] = useState('local');
  const [isDarkMode, setIsDarkMode] = useState(true);
  const [showTranscript, setShowTranscript] = useState(false);
  const messagesEndRef = useRef<HTMLDivElement>(null);

  const scrollToBottom = () => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  };

  useEffect(() => {
    scrollToBottom();
  }, [messages]);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!input.trim()) return;

    const userMsg = { id: Date.now(), role: 'user', content: input };
    setMessages(prev => [...prev, userMsg]);
    setInput('');

    const response = await fetch('/api/chat', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ messages }),
    });

    const data = await response.json();
    const assistantMsg = { id: Date.now() + 1, role: 'assistant', content: data.messages[data.messages.length - 1].content };
    setMessages(prev => [...prev, assistantMsg]);
  };

  const handleVoiceToggle = () => {
    setIsStandby(!isStandby);
  };

  const handleBrainSwitch = async () => {
    const newBrain = activeBrain === 'local' ? 'cloud' : 'local';
    setActiveBrain(newBrain);
  };

  const handleThemeToggle = () => {
    setIsDarkMode(!isDarkMode);
  };

  return (
    <div className={`h-full flex flex-col ${isDarkMode ? 'bg-gray-950' : 'bg-gray-100'}`}>
      {/* Header */}
      <div className="p-4 border-b border-gray-800 flex items-center justify-between">
        <div className="flex items-center gap-4">
          <div className="flex items-center gap-2">
            <div className={`px-3 py-1 rounded-full text-xs ${activeBrain === 'local' ? 'bg-green-500/20 text-green-400' : 'bg-blue-500/20 text-blue-400'}`}>
              {activeBrain === 'local' ? 'Local' : 'Cloud'}
            </div>
          </div>
        </div>

        <div className="flex items-center gap-2">
          <button
            onClick={handleVoiceToggle}
            className={`flex items-center gap-2 px-4 py-2 rounded-lg transition-colors ${
              isStandby ? 'bg-yellow-500/20 text-yellow-400 hover:bg-yellow-500/30' : 'bg-green-500/20 text-green-400 hover:bg-green-500/30'
            }`}
          >
            {isStandby ? (
              <>
                <Mic size={16} />
                <span className="text-sm">Standby</span>
              </>
            ) : (
              <>
                <Mic size={16} />
                <span className="text-sm">LIVE</span>
              </>
            )}
          </button>

          <button
            onClick={handleBrainSwitch}
            className="p-2 rounded-lg bg-gray-800 hover:bg-gray-700 text-gray-400 transition-colors"
          >
            <Settings size={16} />
          </button>

          <button
            onClick={handleThemeToggle}
            className="p-2 rounded-lg bg-gray-800 hover:bg-gray-700 text-gray-400 transition-colors"
          >
            {isDarkMode ? <Sun size={16} /> : <Moon size={16} />}
          </button>
        </div>
      </div>

      {/* Messages */}
      <div className="flex-1 overflow-y-auto p-4 space-y-4">
        {messages.map((msg) => (
          <div
            key={msg.id}
            className={`flex ${msg.role === 'user' ? 'justify-end' : 'justify-start'}`}
          >
            <div
              className={`max-w-2xl rounded-2xl px-4 py-3 ${
                msg.role === 'user'
                  ? 'bg-blue-600 text-white'
                  : 'bg-gray-800 text-gray-100'
              }`}
            >
              <div className="flex items-center gap-2 mb-2">
                {msg.role === 'assistant' && <Bot size={14} />}
                <span className="text-xs opacity-70">{msg.role}</span>
              </div>
              <div className="text-sm whitespace-pre-wrap">{msg.content}</div>
            </div>
          </div>
        ))}
        <div ref={messagesEndRef} />
      </div>

      {/* Input */}
      <div className="p-4 border-t border-gray-800">
        <form onSubmit={handleSubmit} className="flex items-center gap-3">
          <input
            type="text"
            value={input}
            onChange={(e) => setInput(e.target.value)}
            placeholder="Type a message..."
            className="flex-1 bg-gray-900 border border-gray-700 rounded-xl px-4 py-3 text-white placeholder-gray-500 focus:outline-none focus:border-blue-500"
          />
          <button
            type="submit"
            className="p-3 rounded-xl bg-blue-600 hover:bg-blue-700 text-white transition-colors"
          >
            <Send size={18} />
          </button>
        </form>
      </div>
    </div>
  );
}
