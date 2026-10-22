.PHONY: help install run build clean clean-all

PYTHON ?= python.exe

.DEFAULT_GOAL := help

help:
	@echo SLIP - Scriptable Layered Image Processor
	@echo.
	@echo Available targets:
	@echo   make install    Install dependencies from requirements.txt
	@echo   make run        Launch SLIP from source
	@echo   make build      Build standalone executable using PyInstaller
	@echo   make clean      Remove temporary build files and pycache
	@echo   make clean-all  Remove all build outputs including the builds directory
	@echo.

install:
	$(PYTHON) -m pip install -r requirements.txt

run:
	$(PYTHON) main.py

build:
	pyinstaller --distpath builds --workpath builds/temp --noconfirm slip.spec

clean:
	$(PYTHON) -c "import shutil, pathlib; [shutil.rmtree(p, ignore_errors=True) for p in ['builds/temp', 'build']]; [p.unlink() for p in pathlib.Path('.').rglob('*.py[co]')]; [shutil.rmtree(p, ignore_errors=True) for p in pathlib.Path('.').rglob('__pycache__')]"

clean-all: clean
	$(PYTHON) -c "import shutil; shutil.rmtree('builds', ignore_errors=True)"
