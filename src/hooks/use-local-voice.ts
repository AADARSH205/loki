import { useState, useEffect, useCallback, useRef } from 'react';

interface VoiceState {
  isLive: boolean;
  isStandby: boolean;
  transcript: string;
  energy: number;
  isListening: boolean;
  isSpeaking: boolean;
  volume: number;
  error: string | null;
}

export function useLocalVoice() {
  const [state, setState] = useState<VoiceState>({
    isLive: false,
    isStandby: true,
    transcript: '',
    energy: 0,
    isListening: false,
    isSpeaking: false,
    volume: 0,
    error: null,
  });

  const audioContextRef = useRef<AudioContext | null>(null);
  const analyserRef = useRef<AnalyserNode | null>(null);
  const microphoneRef = useRef<MediaStreamAudioSourceNode | null>(null);
  const transcriptRef = useRef<string>('');
  const isBargeInRef = useRef<boolean>(false);

  // Initialize audio context
  useEffect(() => {
    const initAudio = async () => {
      try {
        const AudioContext = window.AudioContext || (window as any).webkitAudioContext;
        audioContextRef.current = new AudioContext();
        
        analyserRef.current = audioContextRef.current.createAnalyser();
        analyserRef.current.fftSize = 256;
        
        // Connect to mic
        const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
        microphoneRef.current = audioContextRef.current.createMediaStreamSource(stream);
        microphoneRef.current.connect(analyserRef.current);
        
        setState(prev => ({ ...prev, isStandby: false, isLive: true }));
      } catch (error) {
        console.error('Voice init error:', error);
        setState(prev => ({
          ...prev,
          error: 'Microphone access required for voice',
        }));
      }
    };

    if (!audioContextRef.current) {
      initAudio();
    }

    return () => {
      audioContextRef.current?.close();
    };
  }, []);

  // Calculate energy
  useEffect(() => {
    if (!analyserRef.current) return;

    const updateEnergy = () => {
      const dataArray = new Uint8Array(analyserRef.current!.frequencyBinCount);
      analyserRef.current!.getByteFrequencyData(dataArray);

      let sum = 0;
      for (let i = 0; i < dataArray.length; i++) {
        sum += dataArray[i];
      }
      const average = sum / dataArray.length;
      const energy = Math.min(average, 100);

      setState(prev => ({
        ...prev,
        energy,
      }));
    };

    const interval = setInterval(updateEnergy, 100);
    return () => clearInterval(interval);
  }, []);

  // Listen for VAD (Voice Activity Detection)
  useEffect(() => {
    if (!microphoneRef.current || !analyserRef.current) return;

    const vadThreshold = 30;
    let silenceDuration = 0;
    let isSilent = true;

    const vadInterval = setInterval(async () => {
      const dataArray = new Uint8Array(analyserRef.current!.frequencyBinCount);
      analyserRef.current!.getByteFrequencyData(dataArray);

      let sum = 0;
      for (let i = 0; i < dataArray.length; i++) {
        sum += dataArray[i];
      }
      const average = sum / dataArray.length;

      if (average > vadThreshold) {
        isSilent = false;
        silenceDuration = 0;
      } else {
        silenceDuration += 100;
        
        if (silenceDuration > 2000 && state.isLive && !state.isSpeaking) {
          // End of speech
          setState(prev => ({
            ...prev,
            isListening: false,
          }));
        }
      }

      // Always listen if live
      setState(prev => ({
        ...prev,
        isListening: !state.isSpeaking,
      }));
    }, 100);

    return () => clearInterval(vadInterval);
  }, [state.isLive, state.isSpeaking]);

  // Push-to-talk handler
  const handlePushToTalk = useCallback(async (onTranscript: (text: string) => void) => {
    if (state.isSpeaking || !audioContextRef.current) {
      return;
    }

    setState(prev => ({ ...prev, isListening: true, transcript: '' }));

    // Record audio
    const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
    const chunks: BlobPart[] = [];

    const reader = new ReadableStream({
      start(controller) {
        const mediaRecorder = new MediaRecorder(stream);

        mediaRecorder.ondataavailable = (e) => {
          if (e.data.size > 0) {
            chunks.push(e.data);
          }
        };

        mediaRecorder.onstop = async () => {
          const audioBlob = new Blob(chunks, { type: 'audio/webm' });
          const arrayBuffer = await audioBlob.arrayBuffer();
          
          // Send to STT endpoint
          const formData = new FormData();
          formData.append('audio', new Blob(chunks), 'voice.webm');
          
          try {
            const response = await fetch('/api/voice/stt', {
              method: 'POST',
              body: formData,
            });

            if (response.ok) {
              const data = await response.json();
              const transcript = data.transcript;
              transcriptRef.current = transcript;
              onTranscript(transcript);
              
              // Auto-scroll transcript
              const transcriptEl = document.getElementById('transcript-panel');
              if (transcriptEl) {
                transcriptEl.scrollTop = transcriptEl.scrollHeight;
              }
            }
          } catch (error) {
            console.error('STT error:', error);
          }
        };

        mediaRecorder.start();
      },
    });

    stream.getTracks().forEach(track => track.stop());
  }, [state.isSpeaking]);

  // Barge-in handler
  useEffect(() => {
    if (!isBargeInRef.current || !audioContextRef.current || state.isSpeaking) {
      return;
    }

    const vadThreshold = 30;
    let silenceDuration = 0;
    let isSilent = true;

    const vadInterval = setInterval(async () => {
      const dataArray = new Uint8Array(analyserRef.current?.frequencyBinCount || 0);
      analyserRef.current?.getByteFrequencyData(dataArray);

      let sum = 0;
      for (let i = 0; i < dataArray.length; i++) {
        sum += dataArray[i];
      }
      const average = sum / dataArray.length;

      if (average > vadThreshold) {
        isSilent = false;
        silenceDuration = 0;
      } else {
        silenceDuration += 100;
        
        if (silenceDuration > 1000) {
          // Barge-in: interrupt current speech
          setState(prev => ({
            ...prev,
            isLive: false,
            isStandby: true,
            isListening: false,
          }));
          
          // Reset transcript
          transcriptRef.current = '';
          
          clearInterval(vadInterval);
        }
      }
    }, 100);

    return () => clearInterval(vadInterval);
  }, [state.isSpeaking]);

  // Volume sync
  useEffect(() => {
    if (!analyserRef.current) return;

    const dataArray = new Uint8Array(analyserRef.current!.frequencyBinCount);
    analyserRef.current!.getByteFrequencyData(dataArray);

    let sum = 0;
    for (let i = 0; i < dataArray.length; i++) {
      sum += dataArray[i];
    }
    const average = sum / dataArray.length;
    const volume = Math.min(average / 2.55, 1);

    setState(prev => ({ ...prev, volume }));
  }, []);

  return {
    state,
    handlePushToTalk,
    transcript: transcriptRef.current,
    onTranscript: (text: string) => {
      transcriptRef.current = text;
      setState(prev => ({ ...prev, transcript: text }));
    },
  };
}

export default useLocalVoice;
