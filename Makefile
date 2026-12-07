.PHONY: help install run test test-software build clean clean-all

ifeq ($(OS),Windows_NT)
PYTHON ?= python.exe
else
PYTHON ?= python3
endif

.DEFAULT_GOAL := help

help:
	@echo SLIP - Scriptable Layered Image Processor. Targets:
	@echo make install - install the dependencies from requirements.txt
	@echo make run - launch SLIP from source
	@echo make test - run the tests on the default OpenGL renderer
	@echo make test-software - run the tests on Mesa llvmpipe, software OpenGL, on Windows and Linux
	@echo make build - build SLIP for this platform, the examples beside it and the release archive
	@echo make clean - remove temporary build files and pycache
	@echo make clean-all - remove all build outputs including the builds directory

install:
	$(PYTHON) -m pip install -r requirements.txt

run:
	$(PYTHON) main.py

test:
	$(PYTHON) -m pytest -q

# The variable is set in Python: make may run recipes through cmd or sh.
test-software:
	$(PYTHON) -c "import os, subprocess, sys; os.environ['SLIP_SOFTWARE_GL'] = '1'; sys.exit(subprocess.call([sys.executable, '-m', 'pytest', '-q']))"

build:
	$(PYTHON) -m PyInstaller --distpath builds --workpath builds/temp --noconfirm slip.spec

clean:
	$(PYTHON) -c "import shutil, pathlib; [shutil.rmtree(p, ignore_errors=True) for p in ['builds/temp', 'build']]; [p.unlink() for p in pathlib.Path('.').rglob('*.py[co]')]; [shutil.rmtree(p, ignore_errors=True) for p in pathlib.Path('.').rglob('__pycache__')]"

clean-all: clean
	$(PYTHON) -c "import shutil; shutil.rmtree('builds', ignore_errors=True)"
