/**
 * Voice channel with Azure AI Speech (browser SDK).
 * - Short-lived token from the app backend (/api/speech/token): the key never reaches the browser.
 * - Continuous STT (language from the token, e.g. en-IE) + DragonHD neural TTS (no <prosody>: HD voices don't support it).
 * - Barge-in: if the customer starts speaking while the assistant talks, playback stops.
 * - The SDK's onAudioEnd sometimes never fires for a streamed utterance (playback stalls in "waiting" at the end of the
 *   audio), which used to block the queue forever: the next utterance also starts once the player has reached the
 *   synthesised duration (or that duration + a margin has elapsed).
 */
import * as sdk from "microsoft-cognitiveservices-speech-sdk";

type Token = { token: string; region: string; voice: string; language: string; exp: number };
let cached: Token | null = null;

async function token(): Promise<Token> {
  if (cached && cached.exp > Date.now()) return cached;
  const r = await fetch("/api/speech/token");
  if (!r.ok) throw new Error("speech token");
  const t = await r.json();
  cached = { ...t, exp: Date.now() + 8 * 60 * 1000 };
  return cached!;
}

export class VoiceChannel {
  private recognizer: sdk.SpeechRecognizer | null = null;
  private player: sdk.SpeakerAudioDestination | null = null;
  private synth: sdk.SpeechSynthesizer | null = null;
  private queue: string[] = [];
  private speakingNow = false;
  private gen = 0;  // bumped by stopSpeaking(): a drain from before a barge-in must not keep draining
  bargeIn = true;
  onFinal: (text: string) => void = () => {};
  onPartial: (text: string) => void = () => {};
  onSpeaking: (on: boolean) => void = () => {};
  onListening: (on: boolean) => void = () => {};
  onError: (e: string) => void = () => {};

  async start() {
    const t = await token();
    const cfg = sdk.SpeechConfig.fromAuthorizationToken(t.token, t.region);
    cfg.speechRecognitionLanguage = t.language;
    cfg.setProperty(sdk.PropertyId.SpeechServiceConnection_EndSilenceTimeoutMs, "900");
    cfg.setProperty(sdk.PropertyId.Speech_SegmentationSilenceTimeoutMs, "900");
    const audio = sdk.AudioConfig.fromDefaultMicrophoneInput();
    this.recognizer = new sdk.SpeechRecognizer(cfg, audio);
    this.recognizer.recognizing = (_s, e) => {
      if (!e.result.text) return;
      this.onPartial(e.result.text);
      if (this.bargeIn && this.speakingNow && e.result.text.split(" ").length >= 2) this.stopSpeaking(); // barge-in
    };
    this.recognizer.recognized = (_s, e) => {
      if (e.result.reason === sdk.ResultReason.RecognizedSpeech && e.result.text.trim()) this.onFinal(e.result.text.trim());
    };
    this.recognizer.canceled = (_s, e) => this.onError(e.errorDetails || "cancelled");
    await new Promise<void>((res, rej) => this.recognizer!.startContinuousRecognitionAsync(() => res(), (e) => rej(e)));
    this.onListening(true);
  }

  /** Hang up: stop listening AND speaking. */
  async stop() {
    this.stopSpeaking();
    await this.stopListening();
  }

  /** Mute the microphone only: the assistant keeps speaking (and queued replies still play). */
  async stopListening() {
    if (this.recognizer) {
      await new Promise<void>((res) => this.recognizer!.stopContinuousRecognitionAsync(() => res(), () => res()));
      this.recognizer.close();
      this.recognizer = null;
    }
    this.onListening(false);
  }

  /** Queue an utterance; utterances are spoken in order. */
  speak(text: string) {
    this.queue.push(text);
    if (!this.speakingNow) void this.drain();
  }

  stopSpeaking() {
    this.gen++;
    this.queue = [];
    try { this.player?.pause(); this.player?.close(); } catch { /* noop */ }
    try { this.synth?.close(); } catch { /* noop */ }
    this.player = null; this.synth = null;
    if (this.speakingNow) { this.speakingNow = false; this.onSpeaking(false); }
  }

  private async drain() {
    const text = this.queue.shift();
    if (!text) { this.speakingNow = false; this.onSpeaking(false); return; }
    this.speakingNow = true; this.onSpeaking(true);
    const gen = this.gen;
    try {
      const t = await token();
      const cfg = sdk.SpeechConfig.fromAuthorizationToken(t.token, t.region);
      cfg.speechSynthesisVoiceName = t.voice;
      this.player = new sdk.SpeakerAudioDestination();
      const player = this.player;
      const done = new Promise<void>((res) => { player.onAudioEnd = () => res(); });
      const synth = this.synth = new sdk.SpeechSynthesizer(cfg, sdk.AudioConfig.fromSpeakerOutput(player));
      const lang = (t.voice.match(/^([a-z]{2}-[A-Z]{2})/i)?.[1]) ?? "en-US";
      const ssml = `<speak version="1.0" xml:lang="${lang}" xmlns="http://www.w3.org/2001/10/synthesis"><voice name="${t.voice}">${escapeXml(text)}</voice></speak>`;
      const started = Date.now();
      const result = await new Promise<sdk.SpeechSynthesisResult>((res, rej) => synth.speakSsmlAsync(ssml, res, (e) => rej(e)));
      try { synth.close(); } catch { /* noop */ }
      if (result.reason === sdk.ResultReason.Canceled) throw new Error(sdk.CancellationDetails.fromResult(result).errorDetails || "speech synthesis cancelled");
      await Promise.race([done, playedThrough(player, result.audioDuration / 1e7, started)]);
    } catch (e: any) {
      this.onError(String(e));
    }
    if (gen === this.gen && this.speakingNow) void this.drain();
  }
}

/** Resolves when the player has reached the synthesised duration, has stalled within 1.5 s of it (the stream's tail is
 * never flushed), or that duration + 3 s has passed since synthesis started. */
function playedThrough(player: sdk.SpeakerAudioDestination, seconds: number, started: number): Promise<void> {
  return new Promise((res) => {
    let last = -1, still = 0;
    const timer = setInterval(() => {
      const t = player.currentTime;
      still = t === last ? still + 250 : 0;
      last = t;
      if (t >= seconds - 0.25 || (still >= 750 && t >= seconds - 1.5) || Date.now() - started > (seconds + 3) * 1000) { clearInterval(timer); res(); }
    }, 250);
  });
}

const escapeXml = (s: string) => s.replace(/[<>&'"]/g, (c) => ({ "<": "&lt;", ">": "&gt;", "&": "&amp;", "'": "&apos;", '"': "&quot;" }[c]!));
