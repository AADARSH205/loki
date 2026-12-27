'use client';

import { useState } from 'react';
import { FileText, X, Table } from 'lucide-react';

export default function PreviewPanel({ content, onClose }: { content: string | null; onClose: () => void }) {
  if (!content) return null;

  return (
    <div className="absolute right-0 top-16 w-96 bg-gray-900 border-l border-gray-800 p-4">
      <div className="flex items-center justify-between mb-4">
        <h3 className="font-semibold flex items-center gap-2">
          <FileText size={16} /> Preview
        </h3>
        <button onClick={onClose} className="p-1 hover:bg-gray-800 rounded">
          <X size={16} />
        </button>
      </div>

      <div className="text-sm text-gray-300 whitespace-pre-wrap max-h-[calc(100vh-8rem)] overflow-y-auto">
        {content}
      </div>
    </div>
  );
}
