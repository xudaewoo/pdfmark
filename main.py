import sys
import threading
import time
import urllib.request

import uvicorn

PORT = 7655
URL = f"http://localhost:{PORT}"


def run_server():
    from server.app import app
    uvicorn.run(app, host="127.0.0.1", port=PORT, log_level="warning")


def wait_for_server(timeout=30):
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            urllib.request.urlopen(f"{URL}/health", timeout=1)
            return True
        except Exception:
            time.sleep(0.3)
    return False


def main():
    t = threading.Thread(target=run_server, daemon=True)
    t.start()

    print("正在启动 pdfmark...")
    if not wait_for_server():
        print("服务启动超时，请检查依赖是否正确安装。")
        sys.exit(1)

    print(f"已启动: {URL}")

    try:
        import webview
        window = webview.create_window("pdfmark", URL, width=1280, height=820, min_size=(960, 600))
        webview.start()
    except ImportError:
        import webbrowser
        webbrowser.open(URL)
        print("已在浏览器中打开，按 Ctrl+C 退出。")
        try:
            t.join()
        except KeyboardInterrupt:
            print("\n已退出。")


if __name__ == "__main__":
    main()
