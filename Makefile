.PHONY: help install run test test-software build clean clean-all

PYTHON ?= python.exe

.DEFAULT_GOAL := help

help:
	@echo SLIP - Scriptable Layered Image Processor
	@echo.
	@echo Available targets:
	@echo   make install    Install dependencies from requirements.txt
	@echo   make run        Launch SLIP from source
	@echo   make test       Run the tests on the default OpenGL renderer
	@echo   make test-software  Run the tests on Mesa llvmpipe (software OpenGL)
	@echo   make build      Build slip.exe, the examples beside it and the release zip
	@echo   make clean      Remove temporary build files and pycache
	@echo   make clean-all  Remove all build outputs including the builds directory
	@echo.

install:
	$(PYTHON) -m pip install -r requirements.txt

run:
	$(PYTHON) main.py

test:
	$(PYTHON) -m pytest -q

test-software:
	set SLIP_SOFTWARE_GL=1&& $(PYTHON) -m pytest -q

build:
	pyinstaller --distpath builds --workpath builds/temp --noconfirm slip.spec

clean:
	$(PYTHON) -c "import shutil, pathlib; [shutil.rmtree(p, ignore_errors=True) for p in ['builds/temp', 'build']]; [p.unlink() for p in pathlib.Path('.').rglob('*.py[co]')]; [shutil.rmtree(p, ignore_errors=True) for p in pathlib.Path('.').rglob('__pycache__')]"

clean-all: clean
	$(PYTHON) -c "import shutil; shutil.rmtree('builds', ignore_errors=True)"
