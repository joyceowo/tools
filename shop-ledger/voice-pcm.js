// Downsample mono input to 16 kHz PCM16 in 50 ms packets.
class LedgerPCM extends AudioWorkletProcessor {
  phase = 0;
  sum = 0;
  count = 0;
  packet = new Int16Array(800);
  cursor = 0;
  process(inputs) {
    const channel = inputs[0][0];
    if (!channel) return true;
    for (const sample of channel) {
      this.sum += sample;
      this.count++;
      this.phase += 16000;
      if (this.phase < sampleRate) continue;
      this.phase -= sampleRate;
      this.packet[this.cursor++] = Math.max(-32768, Math.min(32767, this.sum / this.count * 32768));
      this.sum = this.count = 0;
      if (this.cursor === this.packet.length) {
        this.port.postMessage(this.packet.buffer, [this.packet.buffer]);
        this.packet = new Int16Array(800);
        this.cursor = 0;
      }
    }
    return true;
  }
}
registerProcessor('ledger-pcm', LedgerPCM);
