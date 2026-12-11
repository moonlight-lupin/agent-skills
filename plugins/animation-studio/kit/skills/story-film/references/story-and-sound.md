# Story, sound and the cut

## Story: show, don't tell

The source series holds attention for minutes with a few seconds of speech. Its plot is a
chain of behaviours the viewer has to read: a character who used to bump into someone on
purpose now steps around him; a glance that lasts too long; a smile that dies when a
remembered sentence comes back. The viewer does the work, and that is why it lands.

Build the story in this order:

1. **Premise in one sentence**, with a want and an obstacle.
2. **The gap between inside and outside.** Decide what each lead feels and what they show
   instead. Drama comes from that gap (loves him, bullies him; grateful, says something
   cold). Every scene should let the audience see the inside while the other character
   sees only the outside.
3. **Beats as behaviour.** For each beat write what is seen. Replace "she is jealous" with
   "she sees them together, looks down, catches her lip in her teeth, turns away".
4. **Setups and payoffs.** Plant a habit early so its change can carry meaning later
   without a word. A repeated action that stops is a line of dialogue you did not need.
5. **Information the audience has and a character lacks.** A sacrifice nobody
   acknowledges, a misattributed rescue, a truth one person learns late. The delayed
   reveal is what the audience waits for.
6. **Dialogue last.** Add a line only where behaviour cannot carry the beat. Cap it: a few
   words per line, a handful of lines per episode.

The mute test: play the sequence silent in your head. If the want, the turn and the payoff
still read, the pictures are doing their job.

## Shot table

```text
# | dur | framing / lens | who | one action | line | carries in | emotion ref | function
```

- One action and one camera idea per row.
- "Carries in" names what links this shot to the previous one (an eyeline, an object, a
  continuing movement) and is restated in full in the prompt.
- "Emotion ref" names an emotion still. At stage 1 none exists, so write a placeholder
  with its meaning ("E2 relief"); the list of placeholders is the order for the emotion
  set. After stage 2, replace each with the real file name and check no placeholder is left.
- "Function" is one word: establish, pressure, turn, reaction, payoff. A row with no
  function is padding.
- Give reaction shots their own rows and real seconds. A held, silent face after a reveal
  does more than the reveal.
- Vary framing between adjacent shots; save the tightest close-up for the moment that
  cannot be taken back.
- Durations should come from the music (below), not from habit.

## Music first

In the source series each scene is cut to the song, including to its lyrics, and the
breakdown credits that for much of the emotional effect. So:

1. Choose or generate the track before the shot table is final. For generated music ask
   `recommend_model` for a music model, and describe tempo, instrumentation and the arc
   (where it holds back, where it opens up). A user-supplied commercial song is theirs
   to license; say so.
2. Map the track: note the timestamps of phrase starts, the lift into the chorus, drops
   and silences. If there are lyrics, note which line falls where.
3. Fit shots to that map. Cuts land on phrase boundaries; the turn of the scene lands on
   the musical lift; a held reaction sits in a pause. Let lyric and image rhyme loosely
   rather than illustrate each other word for word.
4. Set each shot's duration from the map, then write the timed beats to that duration.

## Dialogue and effects

- Keep the generated dialogue take when the delivery is good. If only the voice is wrong,
  replace it with a text-to-speech or voice-conversion pass and a lip-sync model; fal's
  audio guidance (`search_guidance`, audio generation) covers voices and consent rules.
- Generated ambience is usually usable under music; generated music inside a clip is not,
  because it will clash with the track. Ask for "no music" in every video prompt.
- Music played on screen (a character at a piano or violin) is the exception: describe
  the playing as an action in the timed beats and ask for "no added score". Expect the
  generated notes to be wrong; replace that audio in the edit with the real phrase and
  keep shots of playing short or framed so finger accuracy does not matter.
- Duck the music by 6–10 dB under each line and bring it back over the held reaction.

## Assembly

ffmpeg is enough: trim each clip to its table duration, concatenate, lay the music, mix
dialogue and ambience, add short fades only where the music asks for them. To remove an
unwanted sound, replace that stretch with room tone from elsewhere in the clip, or cut
it out; do not just turn it down. Set loudness with one fixed gain for the whole film.
A normaliser that adjusts over time (ffmpeg's `loudnorm` in its default mode) lifts
quiet passages, and brought back a line that had been turned down to near silence. Burn in titles or subtitles here, never in a video prompt, because
models misspell text. Then watch the whole cut with sound before calling it finished, and
note any shot that now feels wrong in context for a reshoot.
