"use strict";

const reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)");
const playEffects = (() => {
  let enabled = preferences.read("sound", true) !== false;
  let audio, output, wood;

  function arm() {
    if (!enabled) return;
    const Audio = window.AudioContext || window.webkitAudioContext;
    if (!Audio) return;
    try {
      if (!audio) {
        audio = new Audio();
        output = audio.createGain();
        output.gain.value = 0.52;
        output.connect(audio.destination);
        wood = audio.createBuffer(1, Math.ceil(audio.sampleRate * 0.08), audio.sampleRate);
        const noise = wood.getChannelData(0);
        for (let i = 0; i < noise.length; i++) noise[i] = Math.random() * 2 - 1;
      }
      if (audio.state === "suspended") void audio.resume().catch(() => {});
    } catch {
      // A device can deny audio while board interactions remain available.
    }
  }

  function envelope(source, start, length, volume) {
    const gain = audio.createGain();
    gain.gain.setValueAtTime(0, start);
    gain.gain.linearRampToValueAtTime(volume, start + 0.004);
    gain.gain.exponentialRampToValueAtTime(0.001, start + length);
    source.connect(gain);
    gain.connect(output);
  }

  function tone(start, frequency, target, duration, volume) {
    const oscillator = audio.createOscillator();
    oscillator.frequency.setValueAtTime(frequency, start);
    oscillator.frequency.exponentialRampToValueAtTime(target, start + duration);
    envelope(oscillator, start, duration, volume);
    oscillator.start(start);
    oscillator.stop(start + duration);
  }

  function stone(color, actor) {
    if (!enabled || !wood || audio.state !== "running") return;
    const start = audio.currentTime + (reducedMotion.matches ? 0 : actor === "computer" ? 0.15 : 0.085);
    const source = audio.createBufferSource();
    source.buffer = wood;
    const filter = audio.createBiquadFilter();
    filter.type = "bandpass";
    filter.frequency.value = color === 1 ? 960 : 1420;
    filter.Q.value = 0.75;
    source.connect(filter);
    envelope(filter, start, 0.07, 0.38);
    source.start(start);
    tone(start, color === 1 ? 435 : 550, color === 1 ? 210 : 255, 0.072, 0.24);
  }

  function finish(game) {
    if (!enabled || audio?.state !== "running") return;
    const notes = game.draw ? [392, 440]
      : game.options.mode === "cpu" && game.winner !== game.options.human ? [392, 329.63]
      : [523.25, 659.25, 783.99];
    notes.forEach((note, index) => tone(audio.currentTime + 0.28 + index * 0.092,
      note, note * 0.997, 0.25, 0.15));
  }

  document.addEventListener("pointerdown", arm, {capture: true, passive: true});
  document.addEventListener("keydown", arm, {capture: true});

  return {
    get enabled() { return enabled; },
    toggle() {
      enabled = !enabled;
      preferences.write("sound", enabled);
      if (enabled) arm();
      if (output) output.gain.setValueAtTime(enabled ? 0.52 : 0, audio.currentTime);
    },
    stone,
    finish,
  };
})();
