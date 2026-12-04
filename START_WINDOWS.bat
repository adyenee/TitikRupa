@echo off
setlocal
cd /d "%~dp0"

where python >nul 2>nul
if errorlevel 1 (
  echo Python belum ditemukan. Install Python 3.10 - 3.12 dan aktifkan opsi Add Python to PATH.
  pause
  exit /b 1
)

if not exist ".venv\Scripts\python.exe" (
  echo [1/3] Membuat virtual environment khusus TitikRupa...
  python -m venv .venv
  if errorlevel 1 goto error
)

call ".venv\Scripts\activate.bat"
if errorlevel 1 goto error

echo [2/3] Memastikan dependency sesuai requirements.txt...
python -m pip install --upgrade pip
if errorlevel 1 goto error
python -m pip install -r requirements.txt
if errorlevel 1 goto error

echo [3/3] Menjalankan TitikRupa 2.4...
echo Browser: alamat port aktif akan ditampilkan di bawah (8000-8010).
echo Tutup jendela terminal ini untuk menghentikan server.
python run.py
if errorlevel 1 goto error
goto end

:error
echo.
echo Terjadi kesalahan saat menyiapkan atau menjalankan TitikRupa.
echo Periksa pesan di atas. Jangan menghapus folder .venv sebelum membaca error.
pause
:end
endlocal
