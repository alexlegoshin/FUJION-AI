#!/bin/bash
cd ~/fujion/cup && ../dispatcher/.venv/bin/python -m unittest -v test_cleanup 2>&1 | tail -30
