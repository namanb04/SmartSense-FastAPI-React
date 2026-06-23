/**
 * audio.js — Browser audio recording and WAV conversion.
 *
 * Handles the two-track recording pipeline:
 *   1. SpeechRecognition API → live transcript
 *   2. MediaRecorder API     → WebM audio chunks
 *
 * After recording stops, converts WebM → WAV using the Web Audio API
 * so librosa on the server can decode it without ffmpeg.
 *
 * Usage:
 *   import { createRecorder } from '../lib/audio'
 *   const recorder = createRecorder({
 *     onTranscriptUpdate: (text) => setTranscript(text),
 *     onStateChange:      (state) => setMicState(state),  // 'idle'|'listening'|'done'
 *     onError:            (msg)  => showToast(msg, 'error'),
 *   })
 *   await recorder.start()
 *   await recorder.stop()   // resolves when WAV is ready
 *   const { transcript, wavBlob } = recorder.getResult()
 */

// ── WAV encoder ─────────────────────────────────────────────────────────────

/**
 * Converts an AudioBuffer (float32 PCM) to a WAV Blob.
 * Must match training pipeline exactly: mono, 22050 Hz, 16-bit PCM.
 * Identical logic to voice_component.py audioBufferToWavB64().
 */
function audioBufferToWavBlob(buffer) {
  const numChannels    = 1
  const sampleRate     = buffer.sampleRate      // 22050 Hz (set in AudioContext)
  const samples        = buffer.getChannelData(0)
  const numSamples     = samples.length
  const bitsPerSample  = 16
  const bytesPerSample = 2
  const dataSize       = numSamples * bytesPerSample

  const wavBuffer = new ArrayBuffer(44 + dataSize)
  const view      = new DataView(wavBuffer)

  const writeStr = (offset, str) => {
    for (let i = 0; i < str.length; i++)
      view.setUint8(offset + i, str.charCodeAt(i))
  }

  // RIFF WAV header
  writeStr(0, 'RIFF')
  view.setUint32(4, 36 + dataSize, true)
  writeStr(8, 'WAVE')
  writeStr(12, 'fmt ')
  view.setUint32(16, 16, true)                                         // PCM chunk size
  view.setUint16(20, 1, true)                                          // PCM = 1
  view.setUint16(22, numChannels, true)
  view.setUint32(24, sampleRate, true)
  view.setUint32(28, sampleRate * numChannels * bytesPerSample, true)  // byte rate
  view.setUint16(32, numChannels * bytesPerSample, true)               // block align
  view.setUint16(34, bitsPerSample, true)
  writeStr(36, 'data')
  view.setUint32(40, dataSize, true)

  // float32 → int16 PCM samples
  let offset = 44
  for (let i = 0; i < numSamples; i++) {
    const s = Math.max(-1, Math.min(1, samples[i]))
    view.setInt16(offset, s < 0 ? s * 0x8000 : s * 0x7FFF, true)
    offset += 2
  }

  return new Blob([wavBuffer], { type: 'audio/wav' })
}

// ── Recorder factory ─────────────────────────────────────────────────────────

export function createRecorder({ onTranscriptUpdate, onStateChange, onError }) {
  let recognition    = null
  let mediaRecorder  = null
  let audioChunks    = []
  let isListening    = false
  let fullTranscript = ''
  let capturedWavBlob = null

  // ── SpeechRecognition setup ───────────────────────────────────────────────
  const SR = window.SpeechRecognition || window.webkitSpeechRecognition

  function initRecognition() {
    if (!SR) {
      onError('Voice mode requires Chrome or Edge (SpeechRecognition API)')
      return false
    }
    recognition = new SR()
    recognition.continuous     = true
    recognition.interimResults = true
    recognition.lang           = 'en-US'

    recognition.onresult = (event) => {
      let finalText = '', interimText = ''
      for (let i = event.resultIndex; i < event.results.length; i++) {
        const t = event.results[i][0].transcript
        event.results[i].isFinal ? (finalText += t + ' ') : (interimText += t)
      }
      fullTranscript += finalText
      onTranscriptUpdate((fullTranscript + interimText).trim())
    }

    recognition.onerror = (e) => {
      console.warn('SpeechRecognition error:', e.error)
      if (e.error === 'not-allowed') {
        onError('Microphone permission denied')
      }
      isListening = false
      onStateChange('done')
    }

    // Restart on timeout/silence while still in listening mode
    recognition.onend = () => {
      if (isListening) {
        try { recognition.start() } catch { /* already starting */ }
      }
    }

    return true
  }

  // ── Public API ────────────────────────────────────────────────────────────

  async function start() {
    fullTranscript  = ''
    audioChunks     = []
    capturedWavBlob = null
    isListening     = true
    onStateChange('listening')
    onTranscriptUpdate('')

    // Init SpeechRecognition on first use
    if (!recognition && !initRecognition()) {
      isListening = false
      onStateChange('idle')
      return
    }

    try { recognition.start() } catch { /* already running */ }

    // Start MediaRecorder
    try {
      const stream   = await navigator.mediaDevices.getUserMedia({ audio: true })
      const mimeType = MediaRecorder.isTypeSupported('audio/webm;codecs=opus')
        ? 'audio/webm;codecs=opus' : 'audio/webm'

      mediaRecorder = new MediaRecorder(stream, { mimeType })
      mediaRecorder.ondataavailable = (e) => {
        if (e.data.size > 0) audioChunks.push(e.data)
      }
      mediaRecorder.start(100)
    } catch (err) {
      mediaRecorder = null
      capturedWavBlob = null
      onError('Microphone access denied — text-only analysis will run')
    }
  }

  async function stop() {
    isListening = false
    try { recognition?.stop() } catch { /* ignore */ }

    if (!mediaRecorder || mediaRecorder.state === 'inactive') {
      onStateChange('done')
      return
    }

    await new Promise((resolve) => {
      mediaRecorder.onstop = async () => {
        mediaRecorder.stream.getTracks().forEach((t) => t.stop())

        const webmBlob = new Blob(audioChunks, { type: mediaRecorder.mimeType })
        try {
          const arrayBuffer = await webmBlob.arrayBuffer()
          const audioCtx    = new AudioContext({ sampleRate: 22050 })
          const audioBuffer = await audioCtx.decodeAudioData(arrayBuffer)
          capturedWavBlob   = audioBufferToWavBlob(audioBuffer)
          await audioCtx.close()
        } catch (err) {
          console.warn('WAV conversion failed:', err)
          capturedWavBlob = null
          onError('Audio conversion failed — text-only analysis will run')
        }

        onStateChange('done')
        resolve()
      }
      mediaRecorder.stop()
    })
  }

  function getResult() {
    return {
      transcript: fullTranscript.trim(),
      wavBlob:    capturedWavBlob,
    }
  }

  function reset() {
    isListening = false
    try { recognition?.abort() } catch { /* ignore */ }
    try {
      if (mediaRecorder?.state !== 'inactive') mediaRecorder?.stop()
    } catch { /* ignore */ }
    audioChunks     = []
    fullTranscript  = ''
    capturedWavBlob = null
    onStateChange('idle')
    onTranscriptUpdate('')
  }

  return { start, stop, getResult, reset, isSupported: !!SR }
}
