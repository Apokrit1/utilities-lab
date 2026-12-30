# Batch Text-to-Speech Generator V2 · Microsoft Edge Neural

A local desktop companion to the original Gemini Canvas Phonetic Edition. The [original Gemini edition](https://gemini.google.com/share/9133a63666c3) is unchanged and remains available through the V1 button or its original link. This is a new implementation of the documented workflow, not an identical copy of the original source.

## Windows
1. Download the folder/ZIP and extract it to a writable folder.
2. Install Python 3.10+ from [python.org/downloads/windows/](https://www.python.org/downloads/windows/) if needed. Include Tcl/Tk (the official Windows installer normally does).
3. Double-click `Start-Windows.bat`. On the first run it creates a private virtual environment and installs the pinned Edge TTS package from PyPI.
4. Paste your text, choose the language and a voice, select the split mode, generate, and save selected clips or a batch ZIP.
5. The V1 button opens the original Gemini Canvas. Google sign-in may be necessary there.

Manual setup: `python -m venv .venv`, then activate it, `python -m pip install -r requirements.txt`, and `python batch_tts.py`. On Linux install your distribution's tkinter package if needed.

## What V2 does
- Live list of voices with all returned languages, including Greek, British English and American English. No voice names hardcoded in the chooser.
- Split pasted text by sentence punctuation, newline, or comma; or synthesize the full text as one clip. Sentence segmentation is heuristic; use newline mode for exact control of abbreviations, decimals and mixed language.
- Adjust speaking rate, pitch (Hz) and volume. The clear speech preset simply reduces rate by 8%; it does not claim phonetic normalisation, acoustic verification, or SSML prosody equivalent to the original Gemini Phonetic Mode.
- Numbered individual MP3 clips; listen via the default desktop MP3 player, export a selected MP3 or ZIP with `index.csv` mapping text, voice, settings and status to each clip. If a clip fails or the user cancels, completed clips can still be saved; failed/cancelled entries remain marked.
- Batch limit 100,000 characters, 500 clips; sequential requests and cancellation between clips. Large single clips may time out; use sentence/line mode.

## Privacy and online requirements
The interface runs locally. Text is sent to Microsoft's online Edge speech service using the community `edge-tts` library. No personal API key, account or paid proxy is required by this implementation. The service is not guaranteed permanently free or available and is not an official supported Microsoft Azure Speech API. Don't send confidential material or personal data. Do not rely on the tool for high-volume service guarantees. Audio remains in memory until you save it or play a preview (a temporary local MP3). ZIP contains the original text so inspect before sharing. V1 uses Gemini and its access requirements are separate.

## Tests
Core split modes, live voice catalogue, audio stream for en-GB Hollie, en-US Ana and el-GR Athina, ZIP integrity/CSV were checked on a Linux cloud computer with edge-tts 7.4.2. No physical Windows runtime or by-ear audio-quality test has been performed. Run offline core tests with `python -m unittest test_core.py`.

[Edge TTS library](https://github.com/rany2/edge-tts) • [Utilities Lab](https://apokrit1.github.io/utilities-lab/)
