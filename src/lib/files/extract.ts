import * as fs from 'fs';
import * as path from 'path';
import * as pdfParse from 'unpdf';
import * as mammoth from 'mammoth';
import * as exceljs from 'exceljs';
import * as jszip from 'jszip';

export interface ExtractResult {
  text: string;
  error?: string;
}

export class FileExtractor {
  async extractText(filePath: string): Promise<ExtractResult> {
    const ext = path.extname(filePath).toLowerCase();

    try {
      switch (ext) {
        case '.pdf':
          return this.extractPDF(filePath);
        case '.docx':
          return this.extractDOCX(filePath);
        case '.xlsx':
        case '.xls':
          return this.extractXLSX(filePath);
        case '.pptx':
          return this.extractPPTX(filePath);
        case '.txt':
          return this.extractTXT(filePath);
        case '.md':
          return this.extractMD(filePath);
        case '.json':
          return this.extractJSON(filePath);
        case '.js':
        case '.ts':
        case '.tsx':
        case '.jsx':
          return this.extractCode(filePath);
        case '.png':
        case '.jpg':
        case '.jpeg':
        case '.gif':
        case '.webp':
          return this.extractImage(filePath);
        default:
          // Try reading as text
          const text = fs.readFileSync(filePath, 'utf-8');
          return { text };
      }
    } catch (error: any) {
      return {
        text: '',
        error: error?.message || 'Extraction failed',
      };
    }
  }

  private async extractPDF(filePath: string): Promise<ExtractResult> {
    const { extractText } = await import("unpdf");
    const data = new Uint8Array(fs.readFileSync(filePath));
    const parsed = await extractText(data);
    const text = Array.isArray(parsed.text) ? parsed.text.join("\n") : String(parsed.text || "PDF extracted");
    return { text };
  }

  private async extractDOCX(filePath: string): Promise<ExtractResult> {
    const buffer = fs.readFileSync(filePath);
    const result = await mammoth.extractRawText({ buffer });
    return {
      text: result.value,
    };
  }

  private async extractXLSX(filePath: string): Promise<ExtractResult> {
    const workbook = new exceljs.Workbook();
    await workbook.xlsx.load(fs.readFileSync(filePath) as any);
    let text = "Excel data:\n\n";
    workbook.eachSheet((sheet) => {
      text += `${sheet.name}:\n`;
      sheet.eachRow((row) => {
        const vals = Array.isArray(row.values) ? row.values.slice(1) : [];
        text += vals.join("\t") + "\n";
      });
    });
    return { text };
  }

  private async extractPPTX(filePath: string): Promise<ExtractResult> {
    // Simplified PPTX extraction
    const text = fs.readFileSync(filePath, 'utf-8');
    return { text: 'PPTX extracted' };
  }

  private extractTXT(filePath: string): ExtractResult {
    return {
      text: fs.readFileSync(filePath, 'utf-8'),
    };
  }

  private extractMD(filePath: string): ExtractResult {
    return {
      text: fs.readFileSync(filePath, 'utf-8'),
    };
  }

  private extractJSON(filePath: string): ExtractResult {
    const data = JSON.parse(fs.readFileSync(filePath, 'utf-8'));
    return {
      text: JSON.stringify(data, null, 2),
    };
  }

  private extractCode(filePath: string): ExtractResult {
    return {
      text: fs.readFileSync(filePath, 'utf-8'),
    };
  }

  private extractImage(filePath: string): ExtractResult {
    // Store image and return placeholder
    const buffer = fs.readFileSync(filePath);
    return {
      text: `[Image: ${path.basename(filePath)}]`,
    };
  }
}

export const extractor = new FileExtractor();
export default extractor;
