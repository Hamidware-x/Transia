#!/usr/bin/env bash
# Removes the program. Settings and translation banks in ~/.config/Transia are kept.
set -eu
rm -rf "$HOME/.local/share/transia"
rm -f "$HOME/.local/bin/transia" "$HOME/.local/share/applications/io.github.farjadshp.Transia.desktop"
echo "Transia removed. Your data is still in ~/.config/Transia"
