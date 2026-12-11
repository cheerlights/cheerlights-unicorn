# An 8-bit lo-fi tune written by the recent colors: each color's chime is a phrase of the melody,
# over four slow seventh chords, a bass and soft drums. Only notes and times here, no sound.
from random import getrandbits

from sound import CHIMES

# Swung sixteenths at 75 beats a minute, in milliseconds: the first of each pair is the longer one.
LONG, SHORT = 228, 172

# The chords, two beats apart from any root: the bass has that. (bass, three chord notes, melody notes to avoid)
CHORDS = (
    (196, (233, 294, 440), ()),  # G minor 9
    (131, (233, 330, 440), (349, 698)),  # C 13
    (175, (220, 330, 392), ()),  # F major 9
    (147, (220, 262, 330), ()),  # D minor 9
)
MELODY = (349, 392, 440, 523, 587, 698, 784, 880, 1047, 1175)  # F major pentatonic, F4 up
# The steps a color's three notes land on, in the first and second half of a bar.
PHRASE = (2, 4, 7)
ANSWER = (10, 13, 14)

KICK = (0, 7, 10)
SNARE = (4, 12)
BASS = {0: 1, 7: 1, 10: 2}  # step: 1 for the root, 2 for an octave up


def rand(n):
    return getrandbits(16) % n


class Tune:
    """events(now) gives each note due: (voice, hertz, loudness from 0 to 1, which color wrote it)."""

    def __init__(self, colors):
        self.colors = colors  # recent Colors, newest first, kept up to date by the app
        self.step = -1
        self.bar = 0
        self.next = None

    def note(self, k, n):
        """Note n of the phrase for the k-th newest color."""
        name = self.colors[k % len(self.colors)].name
        return MELODY[CHIMES.get(name, (0, 4, 7))[n]]

    def events(self, now):
        if self.next is None:
            self.next = now
        if abs(now - self.next) > 1000:  # after a long pause, go on from here instead of catching up
            self.next = now
        due = []
        while now >= self.next:
            self.step += 1
            if self.step == 16:
                self.step = 0
                self.bar += 1
            self.next += SHORT if self.step & 1 else LONG
            due += self.play(self.step, self.bar)
        return due

    def play(self, step, bar):
        root, chord, avoid = CHORDS[bar % 4]
        out = []
        resting = bar % 8 == 7  # the drums breathe at the end of every eighth bar
        if step == 0:
            out += [("chord%d" % i, hz, 0.5, None) for i, hz in enumerate(chord)]
        elif step == 10 and bar & 1:
            out += [("chord%d" % i, hz, 0.28, None) for i, hz in enumerate(chord)]
        if step in BASS:
            out.append(("bass", root * BASS[step], 0.6 if step == 0 else 0.4, None))
        if step in KICK and not (resting and step):
            out.append(("kick", 82, 0.9 if step == 0 else 0.6, None))
        if step in SNARE and not (resting and step == 12):
            out.append(("snare", 900, 0.4, None))
        if step % 2 == 0 and not resting:
            out.append(("hat", 3000, 0.2 if step % 4 else 0.1, None))
        # two colors a bar, newest first through the last eight; the odd bars leave more room
        for steps, half in ((PHRASE, 0), (ANSWER, 1)):
            if step in steps and (bar & 1 == 0 or half == 0 or rand(3)):
                k = (bar % 4) * 2 + half
                hz = self.note(k, steps.index(step))
                if hz in avoid:
                    hz = MELODY[MELODY.index(hz) + 1]
                out.append(("lead", hz, 0.34 + rand(10) / 100, k % len(self.colors)))
        return out
