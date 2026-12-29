import { useEffect, useRef, useState } from 'react';
import { Download, Headphones, Pause, Play, SkipForward, Square } from 'lucide-react';
import { api } from '../services/api';
import type { PodcastLine } from '../types/newsroom';

interface AudioBriefingPlayerProps {
  editionId: string;
  title: string;
  script: PodcastLine[];
  onNotify: (msg: string, isError?: boolean) => void;
}

const SPEEDS = [1, 1.25, 1.5, 2];

export function AudioBriefingPlayer({ editionId, title, script, onNotify }: AudioBriefingPlayerProps) {
  const [isPlaying, setIsPlaying] = useState(false);
  const [currentIdx, setCurrentIdx] = useState(0);
  const [speedIdx, setSpeedIdx] = useState(0);
  const [downloadingMp3, setDownloadingMp3] = useState(false);
  const playingRef = useRef(false);

  const supportsSpeech = typeof window !== 'undefined' && 'speechSynthesis' in window;

  const stopPlayback = () => {
    playingRef.current = false;
    setIsPlaying(false);
    if (supportsSpeech) {
      window.speechSynthesis.cancel();
    }
  };

  useEffect(() => {
    return () => {
      playingRef.current = false;
      if (supportsSpeech) {
        window.speechSynthesis.cancel();
      }
    };
  }, [editionId, supportsSpeech]);

  const speakFromIndex = (idx: number) => {
    if (!supportsSpeech) {
      onNotify('Browser speech synthesis is unavailable here. Try MP3 download.', true);
      return;
    }
    if (idx >= script.length) {
      stopPlayback();
      setCurrentIdx(0);
      return;
    }
    window.speechSynthesis.cancel();
    const line = script[idx];
    const utt = new SpeechSynthesisUtterance(line.text);
    const voices = window.speechSynthesis.getVoices();
    const engVoices = voices.filter((v) => v.lang.startsWith('en'));
    if (engVoices.length >= 2) {
      utt.voice = line.speaker === 'Anchor' ? engVoices[0] : engVoices[1];
    } else if (engVoices.length === 1) {
      utt.voice = engVoices[0];
    }
    utt.pitch = line.speaker === 'Anchor' ? 1.0 : 1.12;
    utt.rate = SPEEDS[speedIdx];

    setCurrentIdx(idx);
    playingRef.current = true;
    setIsPlaying(true);

    utt.onend = () => {
      if (playingRef.current) {
        speakFromIndex(idx + 1);
      }
    };
    utt.onerror = () => {
      playingRef.current = false;
      setIsPlaying(false);
    };
    window.speechSynthesis.speak(utt);
  };

  const togglePlay = () => {
    if (isPlaying) {
      stopPlayback();
    } else {
      speakFromIndex(currentIdx);
    }
  };

  const handleSkip = () => {
    const next = (currentIdx + 1) % script.length;
    if (isPlaying) {
      speakFromIndex(next);
    } else {
      setCurrentIdx(next);
    }
  };

  const handleDownloadMp3 = async () => {
    setDownloadingMp3(true);
    try {
      const resp = await fetch(api.audioUrl(editionId));
      if (!resp.ok) {
        const data = await resp.json().catch(() => ({}));
        throw new Error(data.detail || 'Neural MP3 export unavailable offline.');
      }
      const blob = await resp.blob();
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = `${title.toLowerCase().replace(/[^a-z0-9]+/g, '-').slice(0, 40)}-briefing.mp3`;
      a.click();
      URL.revokeObjectURL(url);
      onNotify('MP3 audio briefing downloaded.');
    } catch (err) {
      onNotify(err instanceof Error ? err.message : 'MP3 download failed.', true);
    } finally {
      setDownloadingMp3(false);
    }
  };

  if (!script.length) {
    return (
      <div className="empty-state" style={{ padding: '24px 16px' }}>
        <Headphones size={24} style={{ marginBottom: 8, opacity: 0.6 }} />
        <p style={{ fontSize: '0.84rem' }}>No audio briefing script was generated for this edition.</p>
      </div>
    );
  }

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
      <div className="player-shell">
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 10 }}>
          <div>
            <div className="mono" style={{ fontSize: '0.62rem', textTransform: 'uppercase', letterSpacing: '0.12em', opacity: 0.72 }}>
              DispatchOS Audio Brief
            </div>
            <div style={{ fontFamily: 'var(--font-display)', fontSize: '1.05rem', fontWeight: 600, marginTop: 2 }}>
              {script[currentIdx]?.speaker ?? 'Anchor'} · Line {currentIdx + 1}/{script.length}
            </div>
          </div>
          <div className={`eq-bars ${isPlaying ? 'playing' : ''}`} aria-hidden="true">
            <span className="eq-bar" />
            <span className="eq-bar" />
            <span className="eq-bar" />
            <span className="eq-bar" />
            <span className="eq-bar" />
          </div>
        </div>

        <div className="player-controls">
          <div style={{ display: 'flex', gap: 6 }}>
            <button type="button" className="btn btn-crimson btn-sm" onClick={togglePlay}>
              {isPlaying ? <Pause size={13} /> : <Play size={13} />}
              {isPlaying ? 'Pause' : 'Listen'}
            </button>
            <button type="button" className="btn btn-sm" onClick={handleSkip} title="Next line">
              <SkipForward size={13} />
            </button>
            {isPlaying && (
              <button type="button" className="btn btn-sm" onClick={stopPlayback} title="Stop">
                <Square size={12} />
              </button>
            )}
          </div>
          <button
            type="button"
            className="btn btn-sm mono"
            onClick={() => setSpeedIdx((i) => (i + 1) % SPEEDS.length)}
            title="Playback speed"
          >
            {SPEEDS[speedIdx]}×
          </button>
        </div>
      </div>

      <button
        type="button"
        className="btn btn-sm"
        onClick={handleDownloadMp3}
        disabled={downloadingMp3}
        style={{ width: '100%' }}
      >
        <Download size={13} />
        {downloadingMp3 ? 'Synthesizing Neural MP3…' : 'Download Dual-Voice MP3 (edge-tts)'}
      </button>

      <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
        <div className="field-label">Synced Two-Host Script</div>
        {script.map((line, i) => (
          <div
            key={`${i}-${line.speaker}`}
            className={`script-line ${i === currentIdx ? 'active' : ''}`}
            onClick={() => (isPlaying ? speakFromIndex(i) : setCurrentIdx(i))}
            role="button"
            tabIndex={0}
            onKeyDown={(e) => e.key === 'Enter' && (isPlaying ? speakFromIndex(i) : setCurrentIdx(i))}
          >
            <span className="script-speaker">{line.speaker}</span>
            <span>{line.text}</span>
          </div>
        ))}
      </div>
    </div>
  );
}
