"""macOS entry point: a small window that keeps the local server running."""

import argparse
import threading
import tkinter as tk
import webbrowser

from app import create_server_on_free_port, is_same_app_running


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--no-browser", action="store_true")
    args, _ = parser.parse_known_args()
    host = "127.0.0.1"

    if is_same_app_running(host, args.port):
        if not args.no_browser:
            webbrowser.open(f"http://{host}:{args.port}")
        return

    server = create_server_on_free_port(host, args.port)
    url = f"http://{host}:{server.server_address[1]}"
    threading.Thread(target=server.serve_forever, daemon=True).start()

    root = tk.Tk()
    root.title("钢琴 MIDI 拟人化")
    root.resizable(False, False)
    tk.Label(
        root,
        text=f"软件正在运行，请在浏览器里使用。\n关闭这个小窗口就会退出软件。\n\n{url}",
        padx=28,
        pady=18,
    ).pack()
    tk.Button(root, text="打开网页", command=lambda: webbrowser.open(url)).pack(pady=(0, 18))
    # Cmd+Q and "Quit" in the Dock
    root.createcommand("tk::mac::Quit", root.destroy)

    if not args.no_browser:
        root.after(600, lambda: webbrowser.open(url))
    root.mainloop()
    server.shutdown()
    server.server_close()


if __name__ == "__main__":
    main()
