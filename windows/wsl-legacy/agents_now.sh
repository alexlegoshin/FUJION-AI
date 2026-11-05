#!/bin/bash
ps -eo pid,etimes,args | grep -E 'bwrap|cup.py agent|agent.py' | grep -v grep | cut -c1-200
