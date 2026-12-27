import { execSync } from "child_process";
import { NextRequest, NextResponse } from 'next/server';
import fs from 'fs/promises';
import path from 'path';

export async function POST(request: NextRequest) {
  try {
    const formData = await request.formData();
    const file = formData.get('file') as File;

    if (!file) {
      return NextResponse.json(
        { error: 'File required' },
        { status: 400 }
      );
    }

    const uploadsDir = path.join(process.cwd(), 'data', 'uploads');
    await fs.mkdir(uploadsDir, { recursive: true });

    // Save file
    const filename = `${Date.now()}-${file.name}`;
    const filePath = path.join(uploadsDir, filename);
    
    const arrayBuffer = await file.arrayBuffer();
    await fs.writeFile(filePath, Buffer.from(arrayBuffer) as any);

    // Extract text based on file type
    const ext = path.extname(file.name).toLowerCase();
    let extractedText: string;

    if (ext === '.md') {
      extractedText = await fs.readFile(filePath, 'utf-8');
    } else if (ext === '.pdf') {
      // Use pdftotext or unpdf
      extractedText = await extractPdfText(filePath);
    } else if (ext === '.docx') {
      extractedText = await extractDocxText(filePath);
    } else if (ext === '.xlsx') {
      extractedText = await extractXlsxText(filePath);
    } else if (ext === '.pptx') {
      extractedText = await extractPptxText(filePath);
    } else if (ext === '.txt' || ext === '.json' || ext === '.ts' || ext === '.tsx' || ext === '.js' || ext === '.css') {
      extractedText = await fs.readFile(filePath, 'utf-8');
    } else if (ext === '.png' || ext === '.jpg' || ext === '.jpeg' || ext === '.gif') {
      // Return image metadata
      extractedText = `Image: ${file.name} (${file.size} bytes)`;
    } else {
      extractedText = `File: ${file.name} (${file.size} bytes)`;
    }

    return NextResponse.json({
      filename,
      ext,
      size: file.size,
      uploadedAt: new Date().toISOString(),
      extractedText: extractedText.substring(0, 1000) + (extractedText.length > 1000 ? '...' : ''),
    });
  } catch (error: any) {
    console.error('File upload error:', error);
    return NextResponse.json(
      { error: error.message || 'File upload failed' },
      { status: 500 }
    );
  }
}

async function extractPdfText(filePath: string): Promise<string> {
  try {
    const { execSync } = await import('child_process');
    return execSync(`pdftotext "${filePath}" -`, { encoding: 'utf-8' });
  } catch {
    return execSync(`unpdf "${filePath}"`, { encoding: 'utf-8' }).trim();
  }
}

async function extractDocxText(filePath: string): Promise<string> {
  try {
    const { execSync } = await import('child_process');
    return execSync(`mammoth convert "${filePath}" -`, { encoding: 'utf-8' });
  } catch {
    return 'Could not extract text from DOCX';
  }
}

async function extractXlsxText(filePath: string): Promise<string> {
  try {
    const { execSync } = await import('child_process');
    return execSync(`unzip -p "${filePath}" - | exceljs | grep -v '^$'`, { encoding: 'utf-8' });
  } catch {
    return 'Could not extract text from XLSX';
  }
}

async function extractPptxText(filePath: string): Promise<string> {
  try {
    const { execSync } = await import('child_process');
    return execSync(`unzip -p "${filePath}" ppt/slides/*.xml | grep -E '<t[^>]*>.*?</t>'`, { encoding: 'utf-8' });
  } catch {
    return 'Could not extract text from PPTX';
  }
}
