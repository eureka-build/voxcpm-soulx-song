SHELL := /bin/bash
ROOT_DIR := $(CURDIR)
PYTHON ?= $(shell if [ -x "$(ROOT_DIR)/venvs/soulx/bin/python" ]; then echo "$(ROOT_DIR)/venvs/soulx/bin/python"; else command -v python3; fi)

.PHONY: build verify probe-exs install-companions clean

build:
	@bash scripts/build_gb_render.sh

verify:
	@for f in scripts/*.sh skills/voxcpm-soulx-song/scripts/*.sh; do bash -n "$$f"; done
	@$(PYTHON) -m py_compile skills/voxcpm-soulx-song/scripts/*.py
	@bash skills/voxcpm-soulx-song/scripts/init_song_project.sh --help >/dev/null
	@echo "[verify] All shell and Python scripts passed syntax checks."

probe-exs: build
	@$(PYTHON) skills/voxcpm-soulx-song/scripts/probe_exs_inventory.py

install-companions:
	@bash scripts/install_companion_skills.sh

clean:
	@rm -rf skills/voxcpm-soulx-song/scripts/__pycache__ bin/gb_render
	@find . -name '.DS_Store' -delete
