#!/bin/bash
B=~/fujion/bench; A=~/archive/2026-09-30/bench-old; mkdir -p $A $B/prompt-weight
[ -f $B/trap_prime.sh ] && mv $B/trap_prime.sh $A/
[ -f $B/trap_prime2.sh ] && mv $B/trap_prime2.sh $B/prompt-weight/trap_prime.sh
for f in $B/trap_*.sh; do [ -f "$f" ] && mv "$f" $B/prompt-weight/; done
mkdir -p $B/probes; for f in ctx_probe ceiling needle gen_probe gen_pp; do [ -f $B/$f.sh ] && mv $B/$f.sh $B/probes/; done
sed -i 's#bench/lib.sh"#bench/lib.sh"#' $B/probes/*.sh $B/prompt-weight/*.sh
grep -l 'lib.sh' $B/probes/*.sh | head -2
