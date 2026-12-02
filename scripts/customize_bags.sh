#!/usr/bin/env bash
# NeonNorrath - bag size customizer (Linux / Steam Deck)
#
# Sizes the inventory "Bags" tab and the bank to the bags you really carry, so
# there is no empty space. Bag sizes come ONLY from EverQuest's own inventory
# dump, so nothing has to be typed in by hand:
#
#   1. In game type:   /outputfile inventory
#   2. Run:            bash customize_bags.sh              (pick your character)
#                 or   bash customize_bags.sh "/path/to/Name_server-Inventory.txt"
#   3. In game type:   /loadskin <this folder's name> 1   (e.g. NeonNorrath, NeonNorrathCyan)
#
# Run it again whenever you change bags.

set -u
DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
KIT="$DIR/horder"
SKIN="$(basename "$DIR")"          # e.g. NeonNorrath, NeonNorrathCyan
GAME="$(cd "$DIR/../.." 2>/dev/null && pwd)"
MAX=50      # highest bag size the skin supports (largest bags in the game)
DEF=10      # used if the file contains something unreadable

declare -A SZ
for i in $(seq 1 12); do SZ[INV$i]=0; done
for i in $(seq 1 24); do SZ[BANK$i]=0; done

sanitize() {                       # anything -> whole number 0..MAX
    local v="${1//[$'\r\t ']/}"
    if [[ "$v" =~ ^-[0-9]+$ ]]; then echo 0; return; fi
    if [[ -z "$v" || ! "$v" =~ ^[0-9]+$ ]]; then echo "$DEF"; return; fi
    v="${v#"${v%%[!0]*}"}"
    [[ -z "$v" ]] && v=0
    if (( ${#v} > 3 )) || (( v > MAX )); then v=$MAX; fi
    echo "$v"
}

import_file() {
    local f="$1" found=0 k v line
    if [[ ! -f "$f" ]]; then echo "  File not found: $f"; return 1; fi
    while IFS= read -r line; do
        k="${line%%=*}"; v="${line#*=}"
        if [[ "$k" =~ ^(INV([1-9]|1[0-2])|BANK([1-9]|1[0-9]|2[0-4]))$ ]]; then
            SZ[$k]="$(sanitize "$v")"; found=$((found + 1))
        fi
    done < <(awk -F'\t' '{ gsub(/\r/, "") }
        $1 ~ /^General [0-9]+$/ { split($1, a, " "); print "INV" a[2] "=" $5 }
        $1 ~ /^Bank[0-9]+$/     { print "BANK" substr($1, 5) "=" $5 }' "$f")
    if (( found == 0 )); then
        echo "  That file has no bag information. Make it in game with:  /outputfile inventory"
        return 1
    fi
    echo "  Read $found bag slots from $(basename "$f")"
}

pick_file() {
    local files f i choice
    shopt -s nullglob
    files=("$GAME"/*-Inventory.txt)
    shopt -u nullglob
    if (( ${#files[@]} == 0 )); then
        echo "  No inventory files found in: $GAME"
        echo "  In game type   /outputfile inventory   then run this again."
        return 1
    fi
    if (( ${#files[@]} == 1 )); then import_file "${files[0]}"; return; fi
    echo "  Characters found (newest file = most up to date):"
    i=1
    for f in "${files[@]}"; do
        printf '    %d) %s   (%s)\n' "$i" "$(basename "$f" -Inventory.txt)" "$(date -r "$f" '+%Y-%m-%d %H:%M' 2>/dev/null)"
        i=$((i + 1))
    done
    read -r -p "  Which character? [1]: " choice
    choice="$(sanitize "${choice:-1}")"
    if (( choice < 1 || choice > ${#files[@]} )); then choice=1; fi
    import_file "${files[$((choice - 1))]}"
}

generate() {
    local key file prefix cfgp nbags out b k n
    for spec in "inv EQUI_InventoryWindow.xml NN_WIGB INV 12" \
                "bank EQUI_BankWnd.xml NN_WCBGB BANK 16" \
                "bigbank EQUI_BigBankWnd.xml NN_WBBGB BANK 24"; do
        read -r key file prefix cfgp nbags <<< "$spec"
        if [[ ! -f "$KIT/${key}_a.xml" || ! -f "$KIT/${key}_b.xml" ]]; then
            echo "  ERROR: $KIT/${key}_a.xml is missing - is this script inside a NeonNorrath skin folder?"
            return 1
        fi
        out="$DIR/$file"
        {
            cat "$KIT/${key}_a.xml"
            for b in $(seq 1 "$nbags"); do
                n="${SZ[$cfgp$b]}"
                for (( k = 0; k < n; k++ )); do
                    printf '\t\t<Pieces>%s%dS%d</Pieces>\r\n' "$prefix" "$b" "$k"
                done
            done
            cat "$KIT/${key}_b.xml"
        } > "$out.tmp" && mv -f "$out.tmp" "$out"
    done
}

summary() {
    local i s=""
    for i in $(seq 1 12); do s+="${SZ[INV$i]} "; done
    echo "  Inventory bags 1-12 : $s"
    s=""
    for i in $(seq 1 16); do s+="${SZ[BANK$i]} "; done
    echo "  Bank bags 1-16      : $s"
}

if [[ ! -d "$KIT" ]]; then
    echo "ERROR: run this from inside a NeonNorrath skin folder (horder/ not found)."
    exit 1
fi
echo
echo "  ==== $SKIN bag customizer ===="
if [[ -n "${1:-}" ]]; then import_file "$1" || exit 1; else pick_file || exit 1; fi
generate || exit 1
echo
summary
echo
echo "  Done! In game type:   /loadskin $SKIN 1"
echo
