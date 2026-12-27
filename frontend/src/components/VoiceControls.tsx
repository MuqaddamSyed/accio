"use client";

import React, { useRef, useState } from "react";
import { Mic, MicOff, Volume2, VolumeX } from "lucide-react";

interface VoiceControlsProps {
  onTranscript: (text: string) => void;
  ttsEnabled: boolean;
  onToggleTts: () => void;
}

export function VoiceControls({ onTranscript, ttsEnabled, onToggleTts }: VoiceControlsProps) {
  const [listening, setListening] = useState(false);
  const recognitionRef = useRef<unknown>(null);

  const toggleMic = () => {
    const win = window as unknown as {
      SpeechRecognition?: new () => {
        lang: string;
        interimResults: boolean;
        maxAlternatives: number;
        onresult: ((e: { results: ArrayLike<ArrayLike<{ transcript: string }>> }) => void) | null;
        onerror: (() => void) | null;
        onend: (() => void) | null;
        start: () => void;
        stop: () => void;
      };
      webkitSpeechRecognition?: new () => {
        lang: string;
        interimResults: boolean;
        maxAlternatives: number;
        onresult: ((e: { results: ArrayLike<ArrayLike<{ transcript: string }>> }) => void) | null;
        onerror: (() => void) | null;
        onend: (() => void) | null;
        start: () => void;
        stop: () => void;
      };
    };

    const SR = win.SpeechRecognition || win.webkitSpeechRecognition;
    if (!SR) {
      alert("Voice input (Web Speech API) is supported in Chrome, Edge, and Safari.");
      return;
    }

    if (listening && recognitionRef.current) {
      (recognitionRef.current as { stop: () => void }).stop();
      setListening(false);
      return;
    }

    const rec = new SR();
    rec.lang = "en-IN";
    rec.interimResults = false;
    rec.maxAlternatives = 1;
    rec.onresult = (event) => {
      const text = event.results[0]?.[0]?.transcript || "";
      if (text.trim()) onTranscript(text.trim());
    };
    rec.onerror = () => setListening(false);
    rec.onend = () => setListening(false);
    recognitionRef.current = rec;
    setListening(true);
    rec.start();
  };

  return (
    <div className="flex items-center gap-1">
      <button
        type="button"
        onClick={toggleMic}
        aria-pressed={listening}
        aria-label={listening ? "Stop voice input" : "Start voice ordering"}
        title={listening ? "Listening (English / Hinglish)..." : "Speak your order (en-IN)"}
        className={`rounded-xl p-2.5 transition ${
          listening
            ? "animate-pulse bg-red-600 text-white"
            : "border border-slate-200 bg-white text-slate-600 hover:bg-slate-50 hover:text-orange-600"
        }`}
      >
        {listening ? <MicOff className="h-4 w-4" aria-hidden="true" /> : <Mic className="h-4 w-4" aria-hidden="true" />}
      </button>

      <button
        type="button"
        onClick={onToggleTts}
        aria-pressed={ttsEnabled}
        aria-label={ttsEnabled ? "Disable Genie voice replies" : "Enable Genie voice replies"}
        title={ttsEnabled ? "Voice replies ON" : "Voice replies OFF"}
        className={`rounded-xl p-2.5 transition ${
          ttsEnabled
            ? "bg-orange-100 text-orange-700"
            : "border border-slate-200 bg-white text-slate-600 hover:bg-slate-50"
        }`}
      >
        {ttsEnabled ? (
          <Volume2 className="h-4 w-4" aria-hidden="true" />
        ) : (
          <VolumeX className="h-4 w-4" aria-hidden="true" />
        )}
      </button>
    </div>
  );
}
