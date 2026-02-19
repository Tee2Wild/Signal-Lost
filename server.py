"""
server.py

Runs `signal_lost.Game` headless and exposes an MJPEG stream at /stream

Run: python server.py
Then open: http://localhost:8000/
"""

import os
os.environ.setdefault('SDL_VIDEODRIVER', 'dummy')

import io
import threading
import time
from flask import Flask, Response, render_template_string
from PIL import Image

import pygame

from signal_lost import Game, FPS


app = Flask(__name__)

latest_frame = None
frame_lock = threading.Lock()
stop_event = threading.Event()


def game_loop():
    global latest_frame
    pygame.init()
    game = Game()
    clock = pygame.time.Clock()

    while not stop_event.is_set():
        dt = clock.tick(FPS) / 1000.0
        # Run one tick: no input
        game.update(dt)
        game.draw()

        # Capture current screen to JPEG bytes
        with frame_lock:
            surf = pygame.display.get_surface()
            if surf is None:
                continue
            data = pygame.image.tostring(surf, 'RGB')
            img = Image.frombytes('RGB', surf.get_size(), data)
            buf = io.BytesIO()
            img.save(buf, format='JPEG', quality=75)
            latest_frame = buf.getvalue()

    pygame.quit()


@app.route('/')
def index():
    return render_template_string('''
        <html><head><title>Signal Lost — Stream</title></head>
        <body style="background:#0b0b0b;color:#cfcfcf;font-family:monospace;">
        <h3>Signal Lost — Live Stream</h3>
        <img src="/stream" style="max-width:100%;height:auto;" />
        <p>Stream served as MJPEG at <code>/stream</code>.</p>
        </body></html>
    ''')


def mjpeg_generator():
    boundary = b'--frame'
    while not stop_event.is_set():
        with frame_lock:
            frame = latest_frame
        if frame is None:
            time.sleep(0.05)
            continue
        yield boundary + b"\r\nContent-Type: image/jpeg\r\nContent-Length: " + str(len(frame)).encode() + b"\r\n\r\n" + frame + b"\r\n"
        time.sleep(1.0 / FPS)


@app.route('/stream')
def stream():
    return Response(mjpeg_generator(), mimetype='multipart/x-mixed-replace; boundary=frame')


def start_server():
    # Start game thread
    t = threading.Thread(target=game_loop, daemon=True)
    t.start()
    try:
        app.run(host='0.0.0.0', port=8000, threaded=True)
    finally:
        stop_event.set()


if __name__ == '__main__':
    start_server()
