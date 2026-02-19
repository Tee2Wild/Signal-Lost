# Signal Lost

Signal Lost is a small 2D horror strategy prototype where you play a remote technician monitoring a facility through unstable radio signals.

Concept
- Survive from 12:00 AM to 6:00 AM by managing signal strength, frequency tuning, power routing, and audio scanning.
- Entities roam the facility; some are only visible on certain frequencies or via audio.

Controls
- `1` / `2` / `3`: Switch frequency bands (Low, Mid, High)
- `A`: Toggle Audio Scanner
- `Q` / `W` / `E`: Route power to `SignalBoost`, `DoorLock`, `LightPulse`
- `SPACE`: Trigger Light Pulse (requires `LightPulse` power assigned)
- `B`: Boost signal (requires `SignalBoost` power assigned)
- `ESC`: Quit

Run
1. Create a virtualenv (recommended):

```bash
python3 -m venv .venv
source .venv/bin/activate
```

2. Install requirements:

```bash
pip install -r requirements.txt
```

3. Run the game:

```bash
python signal_lost.py
```

Notes
- The game is intentionally simple and expandable; it draws visuals procedurally and avoids external assets.
- Tweak `NIGHT_SECONDS` in `signal_lost.py` to speed up or lengthen the night.

Design / Mechanics Summary
- Signal Strength: drains over time and faster while scanning; hitting 0% causes a loss.
- Frequency Tuning: different bands reveal different rooms; switching causes distortion/delay.
- Audio Scanner: shows waveform and detects movement direction; costs extra signal.
- Power Grid: assign limited points to `SignalBoost`, `DoorLock`, and `LightPulse`.
- Entities: `Static Walker` (visual), `Whisper` (audio-only), `Glitch` (scrambles controls & raises corruption).

License
- MIT-style permissive use for this prototype.
# Signal-Lost
A game based off of FNAF, where frequency is key. You can use this on the web, which makes the game WAY more local.
