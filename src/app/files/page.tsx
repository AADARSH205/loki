'use client';

import { useState, DragEvent } from 'react';
import { Upload, File, Search, MessageSquare, X } from 'lucide-react';
import PreviewPanel from '@/components/PreviewPanel';

export default function FilesPage() {
  const [files, setFiles] = useState([
    { id: 1, name: 'research_notes.md', type: 'md', size: '2.4 KB', uploaded: '2 hours ago' },
    { id: 2, name: 'project_specs.pdf', type: 'pdf', size: '1.2 MB', uploaded: '5 hours ago' },
    { id: 3, name: 'meeting_notes.docx', type: 'docx', size: '45 KB', uploaded: '1 day ago' },
  ]);
  const [input, setInput] = useState('');
  const [selectedFile, setSelectedFile] = useState<File | null>(null);

  const handleDrop = (e: DragEvent<HTMLDivElement>) => {
    e.preventDefault();
    // Handle file upload
  };

  const handleFileUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    // Handle file upload
  };

  return (
    <div className="h-full flex flex-col">
      {/* Header */}
      <div className="p-4 border-b border-gray-800 flex items-center justify-between">
        <h1 className="text-xl font-bold">Files</h1>

        <label className="flex items-center gap-2 px-4 py-2 bg-blue-600 hover:bg-blue-700 text-white rounded-lg cursor-pointer transition-colors">
          <Upload size={16} />
          <span className="text-sm">Upload</span>
          <input
            type="file"
            multiple
            accept=".md,.pdf,.docx,.xlsx,.pptx,.txt,.json,.ts,.tsx,.js,.css"
            onChange={handleFileUpload}
            className="hidden"
          />
        </label>
      </div>

      {/* Upload Drop Zone */}
      <div
        onDragOver={(e) => e.preventDefault()}
        onDrop={handleDrop}
        className="flex-1 p-4 border-2 border-dashed border-gray-800 rounded-xl flex flex-col items-center justify-center text-gray-500"
      >
        <Upload size={48} className="mb-4 opacity-50" />
        <p className="text-sm">Drag and drop files here</p>
        <p className="text-xs mt-1">or click Upload</p>
        <input
          type="file"
          multiple
          accept=".md,.pdf,.docx,.xlsx,.pptx,.txt,.json,.ts,.tsx,.js,.css"
          onChange={handleFileUpload}
          className="hidden"
        />
      </div>

      {/* File List */}
      <div className="p-4 border-t border-gray-800">
        <div className="flex items-center gap-4 mb-4">
          <div className="flex-1 relative">
            <Search className="absolute left-3 top-1/2 -translate-y-1/2 text-gray-500" size={16} />
            <input
              type="text"
              placeholder="Search files..."
              value={input}
              onChange={(e) => setInput(e.target.value)}
              className="w-full bg-gray-900 border border-gray-700 rounded-lg pl-10 pr-4 py-2 text-sm text-white placeholder-gray-500 focus:outline-none focus:border-blue-500"
            />
          </div>
          <button className="flex items-center gap-2 px-4 py-2 bg-purple-600 hover:bg-purple-700 text-white rounded-lg text-sm transition-colors">
            <MessageSquare size={16} />
            Ask Loki
          </button>
        </div>

        <div className="space-y-2">
          {files.map((file) => (
            <div
              key={file.id}
              onClick={() => setSelectedFile(file as any)}
              className="flex items-center justify-between p-3 bg-gray-900 border border-gray-800 rounded-lg cursor-pointer hover:bg-gray-800 transition-colors"
            >
              <div className="flex items-center gap-3">
                <File className={`text-${file.type === 'pdf' ? 'red' : file.type === 'md' ? 'blue' : 'green'}-400`} size={18} />
                <div>
                  <div className="text-sm font-medium text-white">{file.name}</div>
                  <div className="text-xs text-gray-500">{file.size} • {file.uploaded}</div>
                </div>
              </div>
              <button className="p-1 hover:bg-gray-800 rounded">
                <X size={14} />
              </button>
            </div>
          ))}
        </div>
      </div>

      {/* Preview Panel */}
      <PreviewPanel content={(selectedFile as any)?.content || null} onClose={() => setSelectedFile(null)} />
    </div>
  );
}
