"""Phoebe - your voice assistant for Windows."""
import logging
import socket
import sys

from config import BASE

logging.basicConfig(filename=str(BASE / "phoebe.log"), level=logging.INFO,
                    format="%(asctime)s %(levelname)s %(message)s")


def single_instance():
    s = socket.socket()
    try:
        s.bind(("127.0.0.1", 47653))
        return s
    except OSError:
        return None


def main():
    lock = single_instance()
    if lock is None:
        print("Phoebe is already running.")
        return
    from app import App
    App(minimized="--minimized" in sys.argv).mainloop()


if __name__ == "__main__":
    main()
