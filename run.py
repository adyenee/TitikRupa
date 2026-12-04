"""Local launcher for TitikRupa 2.4."""
from __future__ import annotations

import socket


def available_port(host: str = "127.0.0.1", start: int = 8000, stop: int = 8010) -> int:
    """Use the preferred port, then fall back if an older TitikRupa is still open."""
    for port in range(start, stop + 1):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            try:
                sock.bind((host, port))
                return port
            except OSError:
                continue
    raise RuntimeError(f"Port {start}-{stop} sedang digunakan. Tutup server lama lalu coba lagi.")


def main() -> None:
    try:
        import uvicorn
        from server import app
        port = available_port()
    except Exception as exc:
        print("TitikRupa belum dapat dimulai.")
        print(f"Detail: {exc}")
        print("Jalankan START_WINDOWS.bat agar dependency dipasang di virtual environment proyek.")
        raise SystemExit(1) from exc

    print(f"TitikRupa berjalan di http://127.0.0.1:{port}")
    if port != 8000:
        print(f"Catatan: port 8000 sedang dipakai aplikasi lain; TitikRupa memakai port {port}.")
    print("Tekan CTRL+C untuk menghentikan server.")
    uvicorn.run(app, host="127.0.0.1", port=port, reload=False, log_level="info")


if __name__ == "__main__":
    main()
