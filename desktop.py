"""Optional Windows desktop launcher. Requires pywebview."""
import threading, time, uvicorn, webview

def serve():
    uvicorn.run("app.main:app", host="127.0.0.1", port=8765, log_level="warning")

if __name__ == "__main__":
    threading.Thread(target=serve, daemon=True).start()
    time.sleep(1.5)
    webview.create_window("RepoLingo · GitHub 仓库翻译器", "http://127.0.0.1:8765", width=1180, height=820, min_size=(760,600))
    webview.start()
