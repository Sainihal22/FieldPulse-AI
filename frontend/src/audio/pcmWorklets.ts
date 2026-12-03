/**
 * Real-time Web Audio API AudioWorklet processors for full-duplex 16kHz PCM capture
 * and 24kHz PCM interruptible playback with instant barge-in queue clearing.
 */

const CAPTURE_WORKLET_CODE = `
class PcmCaptureProcessor extends AudioWorkletProcessor {
  constructor() {
    super();
    this._buffer = [];
    this._targetRate = 16000;
    this._ratio = sampleRate / this._targetRate;
    this._phase = 0;
  }

  process(inputs) {
    const input = inputs[0];
    if (!input || !input[0] || input[0].length === 0) return true;
    const channel = input[0];

    let sumSq = 0;
    for (let i = 0; i < channel.length; i++) {
      sumSq += channel[i] * channel[i];
    }
    const rms = Math.sqrt(sumSq / channel.length);

    while (this._phase < channel.length) {
      const idx = Math.floor(this._phase);
      const sample = Math.max(-1, Math.min(1, channel[idx]));
      this._buffer.push(sample < 0 ? sample * 0x8000 : sample * 0x7fff);
      this._phase += this._ratio;
    }
    this._phase -= channel.length;

    if (this._buffer.length >= 1600) {
      const int16 = new Int16Array(this._buffer.splice(0, 1600));
      this.port.postMessage({ pcmBuffer: int16.buffer, rms }, [int16.buffer]);
    } else {
      this.port.postMessage({ rms });
    }
    return true;
  }
}
registerProcessor('pcm-capture-processor', PcmCaptureProcessor);
`;

const PLAYBACK_WORKLET_CODE = `
class PcmPlaybackProcessor extends AudioWorkletProcessor {
  constructor() {
    super();
    this._queue = [];
    this._readIndex = 0;
    this._current = null;
    this._sourceRate = 24000;
    this._ratio = this._sourceRate / sampleRate;
    this._srcPos = 0;
    this._carryByte = null;

    this.port.onmessage = (event) => {
      if (event.data && event.data.type === 'flush') {
        this._queue = [];
        this._current = null;
        this._srcPos = 0;
        this._carryByte = null;
        return;
      }
      if (event.data && event.data.pcm24k) {
        const incoming = new Uint8Array(event.data.pcm24k);
        let bytes = incoming;
        if (this._carryByte !== null) {
          bytes = new Uint8Array(incoming.length + 1);
          bytes[0] = this._carryByte;
          bytes.set(incoming, 1);
          this._carryByte = null;
        }
        const evenLen = bytes.length - (bytes.length % 2);
        if (bytes.length % 2 === 1) {
          this._carryByte = bytes[bytes.length - 1];
        }
        if (evenLen >= 2) {
          const aligned = bytes.slice(0, evenLen);
          this._queue.push(new Int16Array(aligned.buffer));
        }
      }
    };
  }

  _nextSample() {
    while (!this._current || this._srcPos >= this._current.length) {
      if (this._queue.length === 0) return null;
      if (this._current) {
        this._srcPos -= this._current.length;
      }
      this._current = this._queue.shift();
    }
    const idx = Math.floor(this._srcPos);
    const val = this._current[idx] / 32768.0;
    this._srcPos += this._ratio;
    return val;
  }

  process(_inputs, outputs) {
    const out = outputs[0];
    if (!out || !out[0]) return true;
    const channel = out[0];
    for (let i = 0; i < channel.length; i++) {
      const s = this._nextSample();
      channel[i] = s === null ? 0 : s;
    }
    return true;
  }
}
registerProcessor('pcm-playback-processor', PcmPlaybackProcessor);
`;

export function alignPcm16Buffer(
  chunk: ArrayBuffer,
  carryByte: number | null,
): { alignedBuffer: ArrayBuffer | null; nextCarryByte: number | null } {
  const incoming = new Uint8Array(chunk);
  let combined = incoming;
  if (carryByte !== null) {
    combined = new Uint8Array(incoming.length + 1);
    combined[0] = carryByte;
    combined.set(incoming, 1);
  }
  const hasOddByte = combined.byteLength % 2 === 1;
  const nextCarryByte = hasOddByte ? combined[combined.byteLength - 1] : null;
  const evenLen = combined.byteLength - (hasOddByte ? 1 : 0);
  if (evenLen < 2) {
    return { alignedBuffer: null, nextCarryByte };
  }
  const aligned = combined.slice(0, evenLen);
  return { alignedBuffer: aligned.buffer, nextCarryByte };
}

export interface AudioDuplexController {
  startCapture: (
    onPcmChunk: (pcm16k: ArrayBuffer) => void,
    onRmsLevel: (rms: number) => void,
    noiseSuppression?: boolean,
  ) => Promise<void>;
  stopCapture: () => Promise<void>;
  enqueuePlayback24k: (pcm24k: ArrayBuffer) => Promise<void>;
  flushPlayback: () => void;
  close: () => Promise<void>;
}

export function createAudioDuplexController(): AudioDuplexController {
  let captureCtx: AudioContext | null = null;
  let captureStream: MediaStream | null = null;
  let captureNode: AudioWorkletNode | null = null;

  let playbackCtx: AudioContext | null = null;
  let playbackNode: AudioWorkletNode | null = null;
  let playbackCarryByte: number | null = null;

  const ensurePlayback = async (): Promise<AudioWorkletNode> => {
    if (!playbackCtx) {
      playbackCtx = new AudioContext({ sampleRate: 24000 });
      const blobUrl = URL.createObjectURL(
        new Blob([PLAYBACK_WORKLET_CODE], { type: "application/javascript" }),
      );
      await playbackCtx.audioWorklet.addModule(blobUrl);
      URL.revokeObjectURL(blobUrl);
      playbackNode = new AudioWorkletNode(playbackCtx, "pcm-playback-processor");
      playbackNode.connect(playbackCtx.destination);
    }
    if (playbackCtx.state === "suspended") {
      await playbackCtx.resume();
    }
    return playbackNode!;
  };

  return {
    async startCapture(onPcmChunk, onRmsLevel, noiseSuppression = true) {
      if (captureCtx) return;
      captureStream = await navigator.mediaDevices.getUserMedia({
        audio: {
          channelCount: 1,
          echoCancellation: true,
          noiseSuppression,
          autoGainControl: true,
        },
      });
      captureCtx = new AudioContext();
      const blobUrl = URL.createObjectURL(
        new Blob([CAPTURE_WORKLET_CODE], { type: "application/javascript" }),
      );
      await captureCtx.audioWorklet.addModule(blobUrl);
      URL.revokeObjectURL(blobUrl);

      const source = captureCtx.createMediaStreamSource(captureStream);
      captureNode = new AudioWorkletNode(captureCtx, "pcm-capture-processor");
      captureNode.port.onmessage = (event) => {
        const { pcmBuffer, rms } = event.data as {
          pcmBuffer?: ArrayBuffer;
          rms?: number;
        };
        if (typeof rms === "number") onRmsLevel(rms);
        if (pcmBuffer) onPcmChunk(pcmBuffer);
      };
      source.connect(captureNode);
      await ensurePlayback();
    },

    async stopCapture() {
      captureNode?.disconnect();
      captureNode = null;
      captureStream?.getTracks().forEach((t) => t.stop());
      captureStream = null;
      if (captureCtx) {
        await captureCtx.close();
        captureCtx = null;
      }
    },

    async enqueuePlayback24k(pcm24k: ArrayBuffer) {
      const { alignedBuffer, nextCarryByte } = alignPcm16Buffer(pcm24k, playbackCarryByte);
      playbackCarryByte = nextCarryByte;
      if (!alignedBuffer) return;
      const node = await ensurePlayback();
      node.port.postMessage({ pcm24k: alignedBuffer }, [alignedBuffer]);
    },

    flushPlayback() {
      playbackCarryByte = null;
      playbackNode?.port.postMessage({ type: "flush" });
    },

    async close() {
      playbackCarryByte = null;
      await this.stopCapture();
      playbackNode?.disconnect();
      playbackNode = null;
      if (playbackCtx) {
        await playbackCtx.close();
        playbackCtx = null;
      }
    },
  };
}
