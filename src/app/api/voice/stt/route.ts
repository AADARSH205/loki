import { NextRequest, NextResponse } from 'next/server';

export async function POST(request: NextRequest) {
  try {
    const formData = await request.formData();
    const audioFile = formData.get('file') as File;

    if (!audioFile) {
      return NextResponse.json(
        { error: 'Audio file required' },
        { status: 400 }
      );
    }

    // Convert to WAV (16kHz mono) using ffmpeg
    const arrayBuffer = await audioFile.arrayBuffer();
    const arrayBufferView = new Uint8Array(arrayBuffer);
    const audioBlob = new Blob([arrayBufferView]);

    // Use whisper-cli for local transcription
    const whisperBin = process.env.WHISPER_BIN || '/opt/homebrew/bin/whisper-cli';
    const modelPath = process.env.WHISPER_MODEL_PATH || '/Users/patilpandurang/.loki/models/ggml-tiny.en.bin';

    const tempDir = '/tmp/loki';
    const wavPath = `${tempDir}/audio.wav`;
    const output = `${tempDir}/transcript.txt`;

    // Ensure temp dir exists
    const fsPromises = await import("fs/promises");
    await fsPromises.mkdir(tempDir, { recursive: true });
    const inputPath = `${tempDir}/input.audio`;
    await fsPromises.writeFile(inputPath, arrayBufferView);

    // Convert to WAV (16kHz mono)
    await import('child_process').then(async cp => {
      const { execSync } = cp;
      try {
        execSync(`ffmpeg -y -i ${inputPath} -ar 16000 -ac 1 -c:a pcm_s16le ${wavPath}`, {
          stdio: 'pipe',
        });
      } catch (e) {
        console.error('FFmpeg conversion error:', e);
      }
    });

    // Transcribe using whisper-cli
    const { execSync } = await import('child_process');
    const transcript = execSync(
      `${whisperBin} -m ${modelPath} -f ${wavPath} --no-timestamps`,
      { encoding: 'utf-8' }
    ).trim();

    return NextResponse.json({ transcript });
  } catch (error: any) {
    console.error('STT error:', error);
    return NextResponse.json(
      { error: error.message || 'STT failed' },
      { status: 500 }
    );
  }
}
