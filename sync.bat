@echo off
rem Pull every connected service and rebuild the library.
rem   sync.bat                    everything
rem   sync.bat anilist imdb       only these
rem   sync.bat simkl-login        connect Simkl once
rem   sync.bat push-simkl         preview what Simkl lacks (add --apply to send)
cd /d "%~dp0"
python scripts\sync.py %*
echo.
pause
