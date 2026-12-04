# How We Transcribed Multilingual Audio With AI

The goal was a transcript you could click to find the corresponding words in an edited MP3. The recordings switched between Tamil and English, sometimes in the same sentence. There were also overlapping exports, changes of speaker inside a file, and recordings that continued across several files. Transcribing each file would give us a first draft. Getting from that draft to a useful listening edition took three more steps: aligning the words, identifying interview boundaries, and carrying the timings through the audio edits.

## Test the language switches first

We started with short excerpts that mixed languages and included difficult words and transitions. We compared a local speech recognizer with a hosted OpenAI voice route on the material itself. The hosted route gave us more usable drafts for this collection. We asked it to keep Tamil in Tamil script and English in English, preserving switches as they happened. Some attempts still rendered English phonetically in another script or disagreed about a name. Those disagreements stayed visible in the review.

We also tried speeding up playback without changing the pitch. Modest acceleration worked for much of the batch. We used normal-speed checks on passages where the wording or a transition mattered. The speed setting was a choice for each excerpt, backed by the trial results. Two short clips never yielded a usable transcript, so we recorded them as unresolved.

## Give each word a place in the original recording

We saved the text from each transcription attempt with the original file’s fingerprint, source interval and playback settings. That let us compare a retry with the earlier result and resume the batch without submitting completed audio again. The voice route handled one session at a time. Local workers could align completed excerpts on the CPU while the next excerpt was being transcribed.

For alignment, we used a local multilingual acoustic model to match the draft words against the original-speed audio. This provided candidate word locations on the source timeline, independent of when text arrived from the voice service. Forced alignment assumes the draft is roughly right. A mistranscribed phrase can still get a plausible timestamp. We flagged weak matches, used wider passage times where appropriate, and checked important edit boundaries with short normal-speed excerpts and the surrounding words.

## Reassemble the interviews

A file boundary often fell in the middle of an interview. We used introductions and conversational continuity to find the interview boundaries. Voice comparisons helped when a passage spanned recordings or the name was unclear. We kept candidate voice matches separate from names so a label could be corrected without running the acoustic analysis again.

We compared waveforms to recognize repeated material in alternate exports. An edited copy could line up at one point and drift or jump at another, so we checked the two ends of an overlapping passage separately. We chose the best-supported continuous version and added distinct continuations in interview order. This produced one cleaned listening file per interviewee while keeping the questions and surrounding conversation.

## Put the timestamps on the listening timeline

Every kept audio span had a source sample range and a starting sample in the output. Say a made-up edit keeps the first 20 seconds, removes seconds 20 through 30, and then resumes the original. A word at 35 seconds in the source now starts at 25 seconds in the edited file. A join works the same way: add the duration already written, then add the word’s offset inside the next kept span.

We applied that mapping to each transcript cue. Words whose estimated times crossed a cut could be left out. The transcript player then sought within the cleaned MP3 using the mapped time. The conversion between timelines was deterministic. The word’s original location still came from an approximate acoustic alignment.

We tested a single edit before running the batch and checked the finished files separately from the transcripts. The full-quality renders preserved the retained decoded samples, while the MP3 listening copies were checked for duration and seekability. Hashes verified that the originals stayed intact. The result was a set of interviews with timestamped transcripts tied to the actual listening files, with enough source history to revise an edit or a name without starting the transcription over.
