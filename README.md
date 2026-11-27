# openaudio_server

`openaudio [folder]` opens a page that records into that folder (default: the current one) and plays everything in it.

- Record button or R: start. Press again: save and select it (tick "play all after recording" to play everything afterwards).
- Enter: replay the selected recording from the start.
- Space: play / pause. While recording it pauses / resumes the recording instead.
- N renames the selected recording (extension kept, never overwrites): Enter saves, Esc cancels; other shortcuts are off while typing.
- Delete (or forward-delete) asks before moving the selected recording to the macOS Trash: Enter confirms, Esc cancels.
- 10 recordings per page. Keys 1–9 and 0 (10th) play from the current page, ← → change page, ↑ ↓ play the previous / next recording.
- `-` / `+` (or `=`) slow down / speed up playback by 0.1×, from 0.5× to 3×.
- Two playback states, set by "continue to next" (or C): off (amber, ONE) stops on the recording just played; on (blue, CONTINUE) carries on to the end. Play all turns it on and starts from the first.
- The selected recording stays selected after it ends or after Stop.
- Files are named `rec-DATE-TIME.webm`. The list (and Play all) includes other audio files in the folder.
- Sort by date modified (oldest first, the default; renaming does not move a recording) or by name: the menu or S. The choice is remembered.
- Server: 127.0.0.1:8790 (`OPENAUDIO_PORT`), log in `~/.cache/openaudio.log`, exits after 3 idle hours.
- After editing `open_audio.py`, restart it: `pkill -f "open_audio.py --_serve"`.

Shell function in `~/.zshrc`:

    openaudio() {
      python3 "$HOME/Documents/technical/github/openaudio_server/open_audio.py" "$@"
    }
