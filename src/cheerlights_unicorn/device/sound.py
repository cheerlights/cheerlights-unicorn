# Sounds from the board's speaker, made with its built-in eight-channel synth: a chime for each color,
# a train whistle, a firework's pop, and the voices of the lo-fi tune.

import machine

# A three-note chime for each color, as notes of a scale that sounds good in any order.
CHIMES = {
    "red": (0, 2, 4),
    "green": (2, 4, 5),
    "blue": (4, 2, 0),
    "cyan": (3, 5, 7),
    "white": (5, 7, 9),
    "oldlace": (4, 5, 4),
    "purple": (1, 3, 1),
    "magenta": (5, 3, 5),
    "yellow": (4, 7, 5),
    "orange": (2, 0, 5),
    "pink": (7, 5, 7),
}
SCALE = (523, 587, 659, 784, 880, 1047, 1175, 1319, 1568, 1760)  # C major pentatonic, C5 up

# voice: (channel, waveforms, attack, decay and release in seconds, loudness)
EFFECTS = {
    "bell0": (0, ("TRIANGLE", "SINE"), 0.005, 0.35, 0.3, 0.6),
    "bell1": (1, ("TRIANGLE", "SINE"), 0.005, 0.35, 0.3, 0.6),
    "bell2": (2, ("TRIANGLE", "SINE"), 0.005, 0.35, 0.3, 0.6),
    "horn0": (3, ("SQUARE", "SINE"), 0.06, 0.45, 0.2, 0.25),
    "horn1": (4, ("SQUARE", "SINE"), 0.06, 0.45, 0.2, 0.25),
    "noise": (5, ("NOISE",), 0.002, 0.22, 0.15, 0.35),
}
TUNE = {
    "chord0": (0, ("TRIANGLE", "SINE"), 0.03, 1.5, 0.4, 0.5),
    "chord1": (1, ("TRIANGLE", "SINE"), 0.03, 1.5, 0.4, 0.5),
    "chord2": (2, ("TRIANGLE", "SINE"), 0.03, 1.5, 0.4, 0.5),
    "bass": (3, ("SQUARE", "TRIANGLE"), 0.008, 0.4, 0.1, 0.45),
    "lead": (4, ("SQUARE",), 0.01, 0.3, 0.15, 0.5),
    "hat": (5, ("NOISE",), 0.001, 0.03, 0.01, 0.5),
    "kick": (6, ("SQUARE", "SINE"), 0.001, 0.08, 0.02, 0.9),
    "snare": (7, ("NOISE",), 0.001, 0.11, 0.05, 0.6),
}


def chime(name):
    """The notes of a color's chime, in hertz; a color outside the palette gets a plain one."""
    return [SCALE[n] for n in CHIMES.get(name, (0, 4, 7))]


class Sound:
    GAP = 4  # frames between a chime's notes

    def __init__(self, unicorn, volume, frame_ms=40):
        self.unicorn = unicorn
        self.frame_ms = frame_ms
        self.channels = None
        self.voices = EFFECTS
        self.queue = []  # (frames to wait, voice, hertz)
        self.ringing = {}  # channel number: frames until its note has rung out and the channel is released
        self.set_volume(volume)

    def set_volume(self, volume):
        self.volume = volume
        self.unicorn.set_volume(volume / 100)
        if volume and self.channels is None:
            self.channels = [self.unicorn.synth_channel(i) for i in range(8)]
            self.tune_up()
            self.unicorn.play_synth()

    def use(self, voices):
        """EFFECTS, or TUNE while the lo-fi scene plays."""
        if voices is not self.voices:
            self.voices = voices
            self.queue = []
            self.tune_up()

    def tune_up(self):
        if self.channels is None:
            return
        for c in self.channels:
            untouched(c.trigger_release)
        self.ringing = {}
        for number, waves, attack, decay, release, loud in self.voices.values():
            c = self.channels[number]
            shape = 0
            for wave in waves:
                shape |= getattr(type(c), wave)
            c.configure(waveforms=shape, attack=attack, decay=decay, sustain=0, release=release, volume=loud)

    def play(self, voice, hz, loud=1.0):
        if self.volume and voice in self.voices:
            number, _, attack, decay, _, level = self.voices[voice]
            c = self.channels[number]

            def start():
                c.frequency(hz)
                c.volume(level * loud)
                c.trigger_attack()

            untouched(start)
            # Once the note has rung out, release the channel: a level left behind by any path then fades in the
            # release time instead of sounding until the next note on that channel.
            self.ringing[number] = int((attack + decay) * 1000 // self.frame_ms) + 2

    def color(self, name):
        if self.volume and self.voices is EFFECTS:
            self.queue = [(i * self.GAP, "bell%d" % i, hz) for i, hz in enumerate(chime(name))]

    def effect(self, kind):
        if not self.volume:
            return
        if kind == "whistle":
            for wait in (14, 24):
                self.queue += [(wait, "horn0", 311), (wait, "horn1", 392)]
        elif kind == "pop":
            self.queue.append((0, "noise", 300))

    def frame(self):
        """Play what is due; call once a frame."""
        if self.queue:
            for wait, voice, hz in self.queue:
                if wait <= 0:
                    self.play(voice, hz)
            self.queue = [(wait - 1, voice, hz) for wait, voice, hz in self.queue if wait > 0]
        for number in list(self.ringing):
            self.ringing[number] -= 1
            if self.ringing[number] <= 0:
                del self.ringing[number]
                untouched(self.channels[number].trigger_release)


def untouched(change):
    """Run a change to a synth channel with interrupts held off.

    The synth's audio interrupt reads a channel's envelope while the main program writes it, and its trigger
    functions write the phase before the timing. An interrupt landing between those writes sees the new phase with
    the old timing, and the note can stay at full volume. Holding interrupts off for these few microseconds makes
    each change whole."""
    state = machine.disable_irq()
    try:
        change()
    finally:
        machine.enable_irq(state)
