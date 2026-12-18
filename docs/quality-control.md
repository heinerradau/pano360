# Review the exported file

| Pass | What to check | What to change |
|---|---|---|
| Muted | Opening is legible, hands reach the target, payoff reads | Reframe or hold the result longer |
| Sound only | Full words, rhythm, cut ambience and sync cues | Restore handles or revise music automation |
| Motion | Horizon, drift, close seam crossings, headroom and zoom | Pick a stable patch, widen, change the move or replace the shot |
| Graphics | Phone UI, type contrast, subtitles, numbers, rights | Move an overlay or choose a clean background |
| Story | Stakes, chronology, evidence and final answer | Cut repetition or restore context |

Watch the entire encoded deliverable in sequence. For each problem record
version, timeline time, intended target, actual failure, change and retest.
Revisit the weakest three passages. Distinguish a sampled check from full
human review. A successful decode alone says nothing about composition.

```sh
ffprobe -v error -show_entries stream=codec_name,width,height,avg_frame_rate,nb_frames,duration -of compact film.mp4
ffmpeg -v error -xerror -i film.mp4 -f null -
```

Compare expected frame count with the sum of the cut lengths. Verify speech
and picture near both ends and after changes of camera file. Check two
consecutive plays for a loop. Check close subjects across the lens boundary
and re-evaluate any detector-based crop on the full-resolution pass.
Read the title, captions and thumbnail for accidental private information.
Hand off the preview or master with limitations, source references and
posting copy if requested. A new cut is a new review version.
