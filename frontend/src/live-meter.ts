export {};

// A silent sink. Only scalar measurements leave the audio rendering thread.
declare const sampleRate: number;
declare const currentTime: number;
declare class AudioWorkletProcessor { readonly port: MessagePort }
declare function registerProcessor(name: string, processor: typeof AudioWorkletProcessor): void;

class ImpactMeter extends AudioWorkletProcessor {
  private size = Math.round(sampleRate / 100);
  private previous = 0;
  private sum = 0;
  private n = 0;

  process(inputs: Float32Array[][]) {
    const mono = inputs[0]?.[0];
    if (!mono) return true;
    for (let i = 0; i < mono.length; i++) {
      this.sum += Math.abs(mono[i] - this.previous);
      this.previous = mono[i];
      if (++this.n === this.size) {
        this.port.postMessage({ time: currentTime + (i + 1) / sampleRate, energy: this.sum / this.size });
        this.n = 0;
        this.sum = 0;
      }
    }
    return true;
  }
}

registerProcessor("impact-meter", ImpactMeter);
