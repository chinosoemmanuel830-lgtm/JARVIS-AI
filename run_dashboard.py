"""Start the JARVIS dashboard.   Run:  python run_dashboard.py"""
import threading
import webbrowser

from dashboard.server import PORT, create_app

if __name__ == "__main__":
    app = create_app()
    url = f"http://127.0.0.1:{PORT}"
    print(f"JARVIS dashboard running at {url}  (press Ctrl+C to stop)")
    threading.Timer(1.5, lambda: webbrowser.open(url)).start()
    app.run(host="127.0.0.1", port=PORT, debug=False, threaded=True)
